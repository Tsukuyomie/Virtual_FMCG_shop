"""Demand forecasts and restocking advice.

Three simple models compete on past weeks they were not trained on, and the most
accurate one makes the forecast. Simple models are easy to explain, and on a few
months of daily data they are hard to beat.
"""
from datetime import date, timedelta
from math import ceil, sqrt

import numpy as np

from analytics import daily_revenue, rows
from catalog import FESTIVALS, festival_name
from periods import last_days

HORIZON = 14
MIN_DAYS = 35
SAFETY = 1.65  # covers about 95% of demand swings while waiting for a delivery
REVIEW_DAYS = 7  # a new order should last a week beyond its delivery


def same_day_last_week(dates, y, future):
    past = dict(zip(dates, y))
    out = []
    for day in future:
        back = day - timedelta(days=7)
        while back not in past and back >= dates[0]:
            back -= timedelta(days=7)
        out.append(past.get(back, float(np.mean(y[-7:]))))
        past[day] = out[-1]
    return np.array(out)


def weekday_pattern(dates, y, future):
    """The recent level, shaped by how each weekday usually compares."""
    recent, days = y[-56:], dates[-56:]
    normal = np.array([d not in FESTIVALS for d in days])
    if normal.sum() >= 21:
        recent, days = recent[normal], [d for d, ok in zip(days, normal) if ok]
    overall = np.median(recent)
    shape = {w: np.median([v for d, v in zip(days, recent) if d.weekday() == w] or [overall])
             / overall for w in range(7)}
    level = np.mean([v / shape[d.weekday()] for d, v in zip(days[-14:], recent[-14:])])
    return np.array([level * shape[d.weekday()] for d in future])


def regression(dates, y, future):
    """Trend + weekday + festivals + start-of-month, fitted to log revenue."""
    def features(days):
        return np.array([[1, (d - dates[-1]).days / 90, *(d.weekday() == w for w in range(1, 7)),
                          np.log(FESTIVALS[d][1]) if d in FESTIVALS else 0, d.day <= 5]
                         for d in days], dtype=float)
    x, target = features(dates), np.log(np.maximum(y, 1))
    penalty = np.diag([0, 1, *[0.1] * 6, 0.02, 0.5])
    beta = np.linalg.solve(x.T @ x + penalty, x.T @ target)
    return np.exp(features(future) @ beta)


MODELS = {"Same day last week": same_day_last_week, "Weekday pattern": weekday_pattern,
          "Regression with festivals": regression}


def backtest(dates, y, horizon=7, folds=4) -> dict[str, dict]:
    """Hide a week, forecast it from the data before it, compare. Repeat."""
    result = {}
    for name, model in MODELS.items():
        actual, predicted = [], []
        for fold in range(folds, 0, -1):
            cut = len(y) - fold * horizon
            if cut < 21:
                continue
            actual.append(y[cut:cut + horizon])
            predicted.append(model(dates[:cut], y[:cut], dates[cut:cut + horizon]))
        a, p = np.concatenate(actual), np.concatenate(predicted)
        # WAPE: total error as a share of total sales.
        result[name] = {"error": float(np.abs(a - p).sum() / a.sum()),
                        "miss": float(np.quantile(np.abs(a - p) / np.maximum(p, 1), 0.8))}
    return result


def forecast_series(dates: list[date], y: np.ndarray, horizon=HORIZON) -> dict | None:
    if len(y) < MIN_DAYS or y.sum() <= 0:
        return None
    dates, y = dates[-180:], y[-180:]
    scores = backtest(dates, y)
    best = min(scores, key=lambda m: scores[m]["error"])
    future = [dates[-1] + timedelta(days=i + 1) for i in range(horizon)]
    values, miss = MODELS[best](dates, y, future), scores[best]["miss"]
    return {
        "model": best, "error": round(scores[best]["error"] * 100, 1),
        "models": [{"model": m, "error": round(s["error"] * 100, 1)} for m, s in scores.items()],
        "forecast": [{"date": d.isoformat(), "revenue": round(float(v), 2),
                      "low": round(float(v * (1 - min(miss, .95))), 2),
                      "high": round(float(v * (1 + miss)), 2), "festival": festival_name(d)}
                     for d, v in zip(future, values)],
    }


def forecast(conn, category=None) -> dict:
    dates, series = daily_revenue(conn, 180)
    if category:
        y = series.get(category, np.zeros(len(dates)))
    else:
        y = np.sum(list(series.values()), axis=0) if series else np.zeros(0)
    result = forecast_series(dates, y)
    if result is None:
        return {"ready": False, "days_available": len(dates), "days_needed": MIN_DAYS}
    history = [{"date": d.isoformat(), "revenue": round(float(v), 2)}
               for d, v in zip(dates[-42:], y[-42:])]
    return {"ready": True, "history": history} | result


def demand_outlook(conn) -> dict[str, float]:
    """Next week's forecast compared with a recent average week, per category."""
    dates, series = daily_revenue(conn, 180)
    outlook = {}
    for category, y in series.items():
        result = forecast_series(dates, y, horizon=7)
        recent = y[-28:].mean() if len(y) >= 28 else 0
        if result and recent:
            ahead = np.mean([p["revenue"] for p in result["forecast"]])
            outlook[category] = float(np.clip(ahead / recent, 0.5, 2.0))
    return outlook


def advise(item: dict) -> dict:
    """How long the stock lasts and how much to order."""
    daily, lead = item["daily_demand"], item["lead_time_days"]
    position = item["on_hand"] + item["on_order"]
    cover = item["on_hand"] / daily if daily else None
    trigger = daily * lead + SAFETY * item["spread"] * sqrt(lead)
    window = lead + REVIEW_DAYS
    target = daily * window + SAFETY * item["spread"] * sqrt(window)
    need = max(0, ceil(target - position)) if position <= trigger and daily else 0
    if item["on_hand"] == 0:
        status = "out"
    elif cover is not None and cover < lead and not item["on_order"]:
        status = "urgent"
    elif need:
        status = "reorder"
    else:
        status = "ok"
    # Sales likely to be lost even if an order is placed now, before it can arrive.
    gap = max(0.0, lead - cover) if cover is not None and not item["on_order"] else 0.0
    return {"days_left": round(cover, 1) if cover is not None else None, "status": status,
            "order_quantity": need, "order_cost": round(need * item["unit_cost"], 2),
            "at_risk": round(gap * daily * item["price"], 2)}


def inventory(conn, category=None) -> dict:
    outlook = demand_outlook(conn)
    period = last_days(29)
    data = rows(conn, """
        WITH daily AS (
            SELECT sku_id, local_time::date AS day, SUM(units)::float AS units
            FROM order_lines WHERE sales_date >= :start AND local_time::date < CAST(:today AS DATE)
            GROUP BY 1, 2
        ), span AS (SELECT GREATEST(COUNT(DISTINCT day), 1)::float AS n FROM daily),
        demand AS (
            SELECT sku_id, SUM(units) / MAX(n) AS mean,
                   SQRT(GREATEST(SUM(units * units) / MAX(n) - POWER(SUM(units) / MAX(n), 2), 0))
                       AS spread
            FROM daily CROSS JOIN span GROUP BY sku_id
        )
        SELECT i.sku_id, m.product_name, m.category, i.on_hand, i.on_order, i.eta,
               i.lead_time_days, m.unit_cost::float AS unit_cost, m.base_price::float AS price,
               COALESCE(d.mean, 0)::float AS mean, COALESCE(d.spread, 0)::float AS spread
        FROM inventory i JOIN sku_master m USING (sku_id) LEFT JOIN demand d USING (sku_id)
        WHERE CAST(:category AS TEXT) IS NULL OR m.category = :category
    """, start=period.start, today=period.end.date(), category=category)
    for r in data:
        r["eta"] = r["eta"].isoformat() if r["eta"] else None
        r["daily_demand"] = r.pop("mean") * outlook.get(r["category"], 1.0)
        r.update(advise(r))
        r["daily_demand"] = round(r["daily_demand"], 1)
        r["spread"] = round(r["spread"], 2)
    order = {"out": 0, "urgent": 1, "reorder": 2, "ok": 3}
    data.sort(key=lambda r: (order[r["status"]], -r["at_risk"], -r["order_cost"]))
    return {
        "items": data,
        "counts": {s: sum(r["status"] == s for r in data) for s in order},
        "stock_value": round(sum(r["on_hand"] * r["unit_cost"] for r in data), 2),
        "order_cost": round(sum(r["order_cost"] for r in data), 2),
        "at_risk": round(sum(r["at_risk"] for r in data), 2),
        "outlook": {c: round((f - 1) * 100, 1) for c, f in outlook.items()},
    }
