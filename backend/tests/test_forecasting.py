from datetime import date, timedelta

import numpy as np
import pytest

from forecasting import advise, forecast_series

DATES = [date(2026, 5, 1) + timedelta(days=i) for i in range(84)]


def test_learns_a_weekly_pattern():
    y = np.array([200.0 if d.weekday() >= 5 else 100.0 for d in DATES])
    result = forecast_series(DATES, y)
    assert result["error"] < 1
    for p in result["forecast"]:
        expected = 200 if date.fromisoformat(p["date"]).weekday() >= 5 else 100
        assert p["revenue"] == pytest.approx(expected, rel=0.03)


def test_most_accurate_model_is_used():
    y = np.random.default_rng(0).normal(100, 10, len(DATES))
    result = forecast_series(DATES, y)
    assert result["error"] == min(m["error"] for m in result["models"])


def test_no_forecast_from_too_little_data():
    assert forecast_series(DATES[:20], np.ones(20)) is None


ITEM = {"daily_demand": 10, "spread": 0, "lead_time_days": 3, "on_hand": 100, "on_order": 0,
        "unit_cost": 5, "price": 8}


@pytest.mark.parametrize("change, status, quantity, at_risk", [
    ({}, "ok", 0, 0),
    ({"on_hand": 30}, "reorder", 70, 0),  # 10 days of demand minus what is there
    ({"on_hand": 10}, "urgent", 90, 160),  # empty for 2 days x 10 units x 8
    ({"on_hand": 0}, "out", 100, 240),
    ({"on_hand": 10, "on_order": 100}, "ok", 0, 0),
    ({"daily_demand": 0}, "ok", 0, 0),
])
def test_restocking_advice(change, status, quantity, at_risk):
    result = advise(ITEM | change)
    assert (result["status"], result["order_quantity"], result["at_risk"]) == (status, quantity, at_risk)
