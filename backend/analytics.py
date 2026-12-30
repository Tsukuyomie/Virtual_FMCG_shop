"""The questions the dashboard asks of the sales data."""
from datetime import timedelta

import numpy as np
from sqlalchemy import Connection, text

from catalog import festival_name
from periods import Period, last_days

IN_PERIOD = ("sales_date >= :start AND sales_date < :end "
             "AND (CAST(:category AS TEXT) IS NULL OR category = :category)")
IN_PREVIOUS = ("sales_date >= :prev_start AND sales_date < :prev_end "
               "AND (CAST(:category AS TEXT) IS NULL OR category = :category)")


def rows(conn: Connection, sql: str, **params) -> list[dict]:
    return [dict(r) for r in conn.execute(text(sql), params).mappings()]


def pct_change(now, before) -> float | None:
    return round((float(now) - float(before)) / float(before) * 100, 1) if before else None


def margin(profit, revenue) -> float | None:
    return round(float(profit) / float(revenue) * 100, 1) if revenue else None


def period_totals(conn, period: Period, category=None, previous=False) -> dict:
    r = rows(conn, f"""
        SELECT COALESCE(SUM(revenue), 0)::float AS revenue,
               COALESCE(SUM(revenue - cost), 0)::float AS profit,
               COUNT(DISTINCT order_id) AS orders, COALESCE(SUM(units), 0) AS units,
               MIN(sales_date) AS first_sale
        FROM order_lines WHERE {IN_PREVIOUS if previous else IN_PERIOD}
    """, **period.params, category=category)[0]
    return r | {"margin": margin(r["profit"], r["revenue"]),
                "aov": round(r["revenue"] / r["orders"], 2) if r["orders"] else None}


def has_full_history(conn, period: Period) -> bool:
    """False when sales began part-way through the comparison period."""
    first = conn.execute(text("SELECT MIN(sales_date) FROM order_lines")).scalar()
    return bool(first and first <= period.params["prev_start"] + timedelta(hours=6))


def summary(conn, period: Period, category=None) -> dict:
    now, before = (period_totals(conn, period, category, p) for p in (False, True))
    comparable = has_full_history(conn, period)
    change = {k: pct_change(now[k], before[k]) if comparable and now[k] is not None else None
              for k in ("revenue", "profit", "orders", "units", "aov")}
    # A margin moves in points, not percent.
    both = comparable and now["margin"] is not None and before["margin"] is not None
    change["margin"] = round(now["margin"] - before["margin"], 1) if both else None
    top = rows(conn, f"""SELECT category, SUM(revenue)::float AS revenue FROM order_lines
                         WHERE {IN_PERIOD} GROUP BY 1 ORDER BY 2 DESC LIMIT 1""",
               **period.params, category=category)
    now.pop("first_sale")
    return now | {"change": change, "top_category": top[0]["category"] if top else None,
                  "label": period.label}


def trend(conn, period: Period, category=None) -> dict:
    """Revenue and profit by hour (up to 2 days) or by day, with the period before."""
    unit = "hour" if period.days <= 2 else "day"
    data = rows(conn, f"""
        WITH slots AS (
            SELECT generate_series(date_trunc('{unit}', CAST(:first AS TIMESTAMP)),
                                   CAST(:last AS TIMESTAMP), INTERVAL '1 {unit}') AS slot
        ), current AS (
            SELECT date_trunc('{unit}', local_time) AS slot, SUM(revenue) AS revenue,
                   SUM(revenue - cost) AS profit, COUNT(DISTINCT order_id) AS orders
            FROM order_lines WHERE {IN_PERIOD} GROUP BY 1
        ), previous AS (
            SELECT date_trunc('{unit}', local_time) + :shift * INTERVAL '1 day' AS slot,
                   SUM(revenue) AS revenue
            FROM order_lines WHERE {IN_PREVIOUS} GROUP BY 1
        )
        SELECT slot, COALESCE(c.revenue, 0)::float AS revenue,
               COALESCE(c.profit, 0)::float AS profit, COALESCE(c.orders, 0) AS orders,
               COALESCE(p.revenue, 0)::float AS previous
        FROM slots LEFT JOIN current c USING (slot) LEFT JOIN previous p USING (slot)
        ORDER BY slot
    """, **period.params, category=category, first=period.start.replace(tzinfo=None),
        last=(period.end - timedelta(microseconds=1)).replace(tzinfo=None))
    comparable = has_full_history(conn, period)
    for r in data:
        r["slot"] = r["slot"].isoformat()
        if not comparable:
            r["previous"] = None
    return {"unit": unit, "points": data}


def grouped(conn, period: Period, by: str, category=None) -> list[dict]:
    """Totals per category or product, with the change from the period before."""
    fields = {"category": "category", "product": "sku_id, product_name, category"}[by]
    key = {"category": "category", "product": "sku_id"}[by]
    data = rows(conn, f"""
        WITH current AS (
            SELECT {fields}, SUM(revenue)::float AS revenue, SUM(revenue - cost)::float AS profit,
                   SUM(units) AS units, COUNT(DISTINCT order_id) AS orders
            FROM order_lines WHERE {IN_PERIOD} GROUP BY {fields}
        ), previous AS (
            SELECT {key}, SUM(revenue)::float AS before FROM order_lines
            WHERE {IN_PREVIOUS} GROUP BY {key}
        )
        SELECT current.*, before FROM current LEFT JOIN previous USING ({key})
        ORDER BY revenue DESC
    """, **period.params, category=category)
    comparable = has_full_history(conn, period)
    for r in data:
        before = r.pop("before")
        r["margin"] = margin(r["profit"], r["revenue"])
        r["change"] = pct_change(r["revenue"], before) if comparable else None
    return data


def products(conn, period: Period, category=None) -> list[dict]:
    """Every product sold, marking those that sell a lot but earn little."""
    data = grouped(conn, period, "product", category)
    if len(data) >= 8:
        big = np.quantile([r["revenue"] for r in data], 0.75)
        thin = np.quantile([r["margin"] for r in data], 0.25)
        for r in data:
            r["thin_margin"] = bool(r["revenue"] >= big and r["margin"] <= thin)
    return data


def basket_sizes(conn, period: Period) -> list[dict]:
    return rows(conn, f"""
        SELECT items, COUNT(*) AS orders FROM (
            SELECT order_id, COUNT(DISTINCT sku_id) AS items FROM order_lines
            WHERE {IN_PERIOD} GROUP BY order_id
        ) t GROUP BY items ORDER BY items
    """, **period.params, category=None)


def overview(conn, period: Period, category=None) -> dict:
    return {"summary": summary(conn, period, category), "trend": trend(conn, period, category),
            "categories": grouped(conn, period, "category"),
            "baskets": basket_sizes(conn, period)}


def busy_hours(conn, category=None, days=28) -> list[dict]:
    """Average orders for each weekday and hour, over complete days only."""
    period = last_days(days + 1)
    return rows(conn, f"""
        WITH hourly AS (
            SELECT local_time::date AS day, EXTRACT(HOUR FROM local_time)::int AS hour,
                   COUNT(DISTINCT order_id) AS orders
            FROM order_lines WHERE {IN_PERIOD} AND local_time::date < CAST(:today AS DATE)
            GROUP BY 1, 2
        ), days AS (
            SELECT EXTRACT(ISODOW FROM day)::int AS weekday, COUNT(DISTINCT day) AS n
            FROM hourly GROUP BY 1
        )
        SELECT weekday, hour, ROUND(SUM(orders) * 1.0 / MAX(n), 1)::float AS orders
        FROM (SELECT *, EXTRACT(ISODOW FROM day)::int AS weekday FROM hourly) h
        JOIN days USING (weekday) GROUP BY 1, 2 ORDER BY 1, 2
    """, **period.params, category=category, today=period.end.date())


def bought_together(conn, days=90, min_orders=30) -> dict:
    """Pairs of product types that share a basket more often than chance."""
    data = rows(conn, """
        WITH baskets AS (
            SELECT DISTINCT order_id, product_type FROM order_lines WHERE sales_date >= :since
        ), total AS (SELECT COUNT(DISTINCT order_id)::float AS n FROM baskets),
        singles AS (SELECT product_type, COUNT(*)::float AS n FROM baskets GROUP BY 1),
        pairs AS (
            SELECT a.product_type AS a, b.product_type AS b, COUNT(*)::float AS n
            FROM baskets a JOIN baskets b
              ON a.order_id = b.order_id AND a.product_type <> b.product_type
            GROUP BY 1, 2 HAVING COUNT(*) >= :min_orders
        )
        SELECT a AS if_bought, b AS also_bought, pairs.n::int AS orders,
               ROUND((100 * pairs.n / sa.n)::numeric, 1)::float AS confidence,
               ROUND((pairs.n * total.n / (sa.n * sb.n))::numeric, 2)::float AS lift
        FROM pairs JOIN singles sa ON sa.product_type = a
        JOIN singles sb ON sb.product_type = b CROSS JOIN total
        WHERE pairs.n * total.n / (sa.n * sb.n) > 1.1
        ORDER BY lift DESC, confidence DESC
    """, since=last_days(days).start, min_orders=min_orders)
    # A->B and B->A have the same lift; keep the direction with more confidence.
    best = {}
    for r in data:
        pair = frozenset((r["if_bought"], r["also_bought"]))
        if pair not in best or r["confidence"] > best[pair]["confidence"]:
            best[pair] = r
    return {"days": days, "pairs": list(best.values())[:15]}


def daily_revenue(conn, days: int) -> tuple[list, dict[str, np.ndarray]]:
    """Revenue of each category on each complete day. Days the shop has no
    record of are left out rather than counted as zero."""
    period = last_days(days + 1)
    data = rows(conn, """
        SELECT local_time::date AS day, category, SUM(revenue)::float AS revenue
        FROM order_lines WHERE sales_date >= :start AND local_time::date < CAST(:today AS DATE)
          AND local_time::date > (SELECT MIN(local_time)::date FROM order_lines)
        GROUP BY 1, 2 ORDER BY 1
    """, start=period.start, today=period.end.date())
    dates = sorted({r["day"] for r in data})
    at = {d: i for i, d in enumerate(dates)}
    series = {c: np.zeros(len(dates)) for c in sorted({r["category"] for r in data})}
    for r in data:
        series[r["category"]][at[r["day"]]] = r["revenue"]
    return dates, series


def anomalies(conn, days=60) -> dict:
    """Days when a category sold far more or less than the same weekday usually does."""
    dates, series = daily_revenue(conn, days + 42)
    found = []
    for category, values in series.items():
        expected = np.full(len(values), np.nan)
        for i, day in enumerate(dates):
            same = [values[j] for j in range(i)
                    if dates[j].weekday() == day.weekday() and (day - dates[j]).days <= 42]
            if len(same) >= 3:
                expected[i] = np.median(same)
        known = ~np.isnan(expected) & (expected > 0) & (values > 0)
        if known.sum() < 14:
            continue
        ratio = np.log(values[known] / expected[known])
        centre = np.median(ratio)
        spread = max(1.4826 * np.median(np.abs(ratio - centre)), 0.05)
        for i, score in zip(np.flatnonzero(known), (ratio - centre) / spread):
            change = values[i] / expected[i] - 1
            if abs(score) >= 3.5 and abs(change) >= 0.25 and (dates[-1] - dates[i]).days < days:
                found.append({
                    "date": dates[i].isoformat(), "category": category,
                    "revenue": round(values[i], 2), "expected": round(expected[i], 2),
                    "change": round(change * 100, 1), "festival": festival_name(dates[i])})
    return {"days": days, "items": sorted(found, key=lambda r: r["date"], reverse=True)}
