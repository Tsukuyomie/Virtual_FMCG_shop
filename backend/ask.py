"""Answers plain-English questions about the shop.

This matches words to a fixed set of measures, groupings and periods. It needs no
AI service, costs nothing, and never turns the visitor's text into SQL.
"""
import re
from datetime import date, datetime, timedelta

import analytics
import forecasting
from catalog import CATEGORIES
from config import TZ
from periods import Period, between, last_days

EXAMPLES = ["Top 5 products by profit this month", "Which hour is busiest?",
            "How did Dairy sell last week?", "Lowest margin category in the last 30 days",
            "What should I reorder?", "Forecast for Snacks", "What is bought with Green Tea?"]
METRICS = [  # first match wins
    ("margin", r"margins?|profitab\w+", "margin"), ("profit", r"profits?|earn\w*", "profit"),
    ("aov", r"average (order|basket|bill)|aov|(order|basket) value", "average order value"),
    ("orders", r"orders?|customers?|busy|busiest|quietest|footfall", "orders"),
    ("units", r"units?|quantity|how many .*sold", "units sold"),
    ("revenue", r"revenue|sales|sell\w*|sold|turnover|made|money|best|worst|top", "revenue"),
]
GROUPS = [("product", r"products?|items?|skus?|bestsell\w+|best[- ]sell\w+"),
          ("category", r"categor(y|ies)|departments?"),
          ("weekday", r"weekdays?|day of the week|(which|what|busiest|quietest|best|worst) day"),
          ("hour", r"hours?|time of day|what time|when"), ("day", r"daily|each day|by day|per day|trend")]
LOWEST = r"lowest|worst|least|bottom|slowest|quietest|weakest|smallest"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def has(pattern: str, question: str) -> bool:
    return re.search(rf"\b({pattern})\b", question) is not None


def find_period(q: str, now: datetime) -> Period:
    today: date = now.date()
    monday, first = today - timedelta(days=today.weekday()), today.replace(day=1)
    match = re.search(r"\b(?:last|past)\s+(\d{1,3})\s+(day|week|month)s?\b", q)
    if match:
        days = int(match[1]) * {"day": 1, "week": 7, "month": 30}[match[2]]
        return last_days(min(max(days, 1), 366), now)
    if has("yesterday", q):
        return between(today - timedelta(days=1), today - timedelta(days=1), "yesterday", now)
    if has("today|right now|so far", q):
        return last_days(1, now)
    if has("this week", q):
        return between(monday, today, "this week", now, 7)
    if has("last week", q):
        return between(monday - timedelta(days=7), monday - timedelta(days=1), "last week", now)
    if has("this month", q):
        return between(first, today, "this month", now)
    if has("last month", q):
        end = first - timedelta(days=1)
        return between(end.replace(day=1), end, "last month", now)
    return last_days(30, now)


def money(value: float) -> str:
    """Indian digit grouping: 1234567 -> ₹12,34,567."""
    sign, digits = "-" if value < 0 else "", str(abs(round(value)))
    head, tail = digits[:-3], digits[-3:]
    while len(head) > 2:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return f"{sign}₹{head},{tail}" if head else f"{sign}₹{tail}"


def show(metric: str, value) -> str:
    if value is None:
        return "not available"
    if metric == "margin":
        return f"{value:.1f}%"
    return money(value) if metric in ("revenue", "profit", "aov") else f"{round(value):,}"


def reply(answer, metric=None, name=None, data=(), understood="", **extra) -> dict:
    return {"answer": answer, "understood": understood, "metric": metric, "metric_name": name,
            "rows": list(data)} | extra


def by_time(conn, period, group, category):
    label = {"hour": "EXTRACT(HOUR FROM local_time)::int",
             "weekday": "EXTRACT(ISODOW FROM local_time)::int", "day": "local_time::date"}[group]
    # An unfinished day would drag its weekday or late hours down, so leave it out.
    averaged = group != "day" and period.days > 1
    condition = "AND local_time::date < CAST(:today AS DATE)" if averaged else ""
    params = period.params | {"category": category}
    params |= {"today": datetime.now(TZ).date()} if averaged else {}
    data = analytics.rows(conn, f"""
        SELECT {label} AS key, SUM(revenue)::float AS revenue, SUM(revenue - cost)::float AS profit,
               COUNT(DISTINCT order_id) AS orders, SUM(units) AS units
        FROM order_lines WHERE {analytics.IN_PERIOD} {condition} GROUP BY 1 ORDER BY 1
    """, **params)
    if averaged:
        # A period can hold five Mondays but four Sundays, so compare averages.
        days = analytics.rows(conn, f"""
            SELECT local_time::date AS day FROM order_lines
            WHERE {analytics.IN_PERIOD} {condition} GROUP BY 1""", **params)
        weekdays = [d["day"].isoweekday() for d in days]
    for r in data:
        key = r.pop("key")
        r["name"] = f"{key:02d}:00" if group == "hour" else WEEKDAYS[key - 1] \
            if group == "weekday" else f"{key:%d %b}"
        r["margin"] = analytics.margin(r["profit"], r["revenue"])
        r["aov"] = r["revenue"] / r["orders"]
        if averaged:
            n = weekdays.count(key) if group == "weekday" else len(weekdays)
            for m in ("revenue", "profit", "orders", "units"):
                r[m] = r[m] / n
    return data


def answer(conn, question: str, now: datetime | None = None) -> dict:
    q = question.lower().strip()
    now = now or datetime.now(TZ)
    category = next((c for c in CATEGORIES if c.lower() in q
                     or c.lower().rstrip("s") in q), None)
    where = f" in {category}" if category else ""

    if has(r"together|pairs?|combos?|bundles?|(bought|buy|goes?) (\w+ )*with", q):
        pairs = analytics.bought_together(conn)["pairs"]
        named = [p for p in pairs if p["if_bought"].lower() in q or p["also_bought"].lower() in q]
        if named or pairs:
            best = (named or pairs)[0]
            return reply(
                f"{best['confidence']:.0f}% of baskets with {best['if_bought']} also have "
                f"{best['also_bought']}, {best['lift']:.1f} times what chance would give.",
                "confidence", "share of baskets",
                [{"name": f"{p['if_bought']} → {p['also_bought']}", "value": p["confidence"]}
                 for p in (named or pairs)[:8]], "Products bought together, last 90 days")
        return reply("There aren't enough orders yet to see what is bought together.")

    if has(r"reorder|restock|stock|run(ning)? (out|low)|inventory", q):
        items = [r for r in forecasting.inventory(conn, category)["items"] if r["order_quantity"]]
        text = (f"{len(items)} products need reordering{where}. The most pressing is "
                f"{items[0]['product_name']}: order {items[0]['order_quantity']} units."
                if items else f"Nothing needs reordering{where} right now.")
        return reply(text, "units_to_order", "units to order",
                     [{"name": r["product_name"], "value": r["order_quantity"]} for r in items[:10]],
                     f"Restocking advice{where}")

    if has(r"forecast\w*|predict\w*|next week|tomorrow|expect\w*|will", q):
        result = forecasting.forecast(conn, category)
        if not result["ready"]:
            return reply("There isn't enough history to forecast yet.")
        tomorrow = has("tomorrow", q)
        week = result["forecast"][1:2 if tomorrow else 8]  # the first forecast day is today
        total = sum(p["revenue"] for p in week)
        span = "tomorrow" if tomorrow else "over the next 7 days"
        return reply(f"Expected revenue{where} {span} is about {money(total)}. In tests on past "
                     f"weeks this forecast was off by {result['error']}% on average.",
                     "revenue", "revenue",
                     [{"name": f"{date.fromisoformat(p['date']):%a %d %b}", "value": p["revenue"]}
                      for p in week], f"Revenue forecast{where}")

    metric, name = next(((m, n) for m, pattern, n in METRICS if has(pattern, q)), (None, None))
    group = next((g for g, pattern in GROUPS if has(pattern, q)), None)
    if not metric and not group and not category:
        return reply("I didn't understand that one. I can answer questions about revenue, profit, "
                     "margin, orders, stock, forecasts and what is bought together.",
                     examples=EXAMPLES)
    metric, name = metric or "revenue", name or "revenue"
    period = find_period(q, now)
    if group == "category":
        category, where = None, ""
    lowest = has(LOWEST, q)
    understood = f"{name.capitalize()}{f' by {group}' if group else ''}{where}, {period.label}"

    if not group:
        now_, before = (analytics.period_totals(conn, period, category, p) for p in (False, True))
        if not now_["orders"]:
            return reply(f"There were no sales{where} {period.label}.", understood=understood)
        text = f"{name.capitalize()}{where} {period.label}: {show(metric, now_[metric])}."
        if analytics.has_full_history(conn, period) and before[metric]:
            text += f" The period before it was {show(metric, before[metric])}."
        return reply(text, metric, name, [], understood)

    if group in ("product", "category"):
        data = analytics.grouped(conn, period, group, category)
        for r in data:
            r["name"] = r["product_name"] if group == "product" else r["category"]
            r["aov"] = r["revenue"] / r["orders"]
    else:
        data = by_time(conn, period, group, category)
    if not data:
        return reply(f"There were no sales{where} {period.label}.", understood=understood)
    ranked = sorted(data, key=lambda r: r[metric], reverse=not lowest)
    averaged = group in ("hour", "weekday") and period.days > 1 and metric not in ("margin", "aov")
    text = (f"{'Lowest' if lowest else 'Highest'} {name}{where}, {period.label}: "
            f"{ranked[0]['name']}, {show(metric, ranked[0][metric])}"
            f"{' on an average day' if averaged else ''}.")
    count = re.search(r"\b(?:top|bottom|best|worst|first)\s+(\d{1,2})\b", q)
    if group in ("product", "category"):
        data = ranked[:max(1, min(int(count[1]) if count else 10, 25))]
    return reply(text, metric, name,
                 [{"name": r["name"], "value": round(r[metric], 2)} for r in data], understood)
