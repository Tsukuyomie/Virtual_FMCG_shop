from datetime import datetime, timedelta

import pytest

import analytics
from config import TZ
from periods import Period, between, last_days, midnight, parse_period

NOON = datetime(2026, 3, 11, 12, 0, tzinfo=TZ)


@pytest.fixture
def today(shop):
    shop.sell(1, NOON - timedelta(days=5), ("M", 1, 50))  # history starts before the comparison
    shop.sell(2, NOON - timedelta(days=1, hours=1), ("M", 2, 100))
    shop.sell(3, NOON - timedelta(hours=20), ("M", 9, 450))  # yesterday at 4 pm: later than now
    shop.sell(4, NOON - timedelta(hours=2), ("M", 2, 100), ("C", 1, 20))
    shop.sell(5, NOON - timedelta(hours=1), ("C", 2, 40))
    return shop, last_days(1, NOON)


def test_summary_counts_customers_and_real_cost(today):
    conn, period = today
    s = analytics.summary(conn, period)
    assert s["revenue"] == 160
    assert s["orders"] == 2  # customers, not products
    assert s["profit"] == 160 - (2 * 30 + 3 * 15)
    assert s["aov"] == 80
    assert s["margin"] == 34.4


def test_change_compares_with_the_same_time_yesterday(today):
    conn, period = today
    assert analytics.summary(conn, period)["change"]["revenue"] == 60.0


def test_no_change_shown_without_enough_history(today):
    conn, _ = today
    assert analytics.summary(conn, last_days(30, NOON))["change"]["revenue"] is None


def test_category_filter(today):
    conn, period = today
    s = analytics.summary(conn, period, "Snacks")
    assert (s["revenue"], s["orders"]) == (60, 2)


def test_basket_sizes(today):
    conn, period = today
    assert analytics.basket_sizes(conn, period) == [{"items": 1, "orders": 1}, {"items": 2, "orders": 1}]


def test_trend_adds_up_to_the_summary(today):
    conn, _ = today
    for period in (last_days(1, NOON), last_days(7, NOON)):
        points = analytics.trend(conn, period)["points"]
        assert sum(p["revenue"] for p in points) == analytics.summary(conn, period)["revenue"]
    assert len(points) == 7


def test_sale_just_after_midnight_counts_for_the_new_day(shop):
    shop.sell(1, datetime(2026, 3, 11, 0, 30, tzinfo=TZ), ("M", 1, 50))
    period = Period(midnight(NOON.date()), NOON, 1, "today")
    assert analytics.summary(shop, period)["orders"] == 1
    assert analytics.trend(shop, period)["points"][0]["revenue"] == 50


def test_bad_periods_are_refused():
    with pytest.raises(ValueError):
        parse_period("fortnight", None, None)
    with pytest.raises(ValueError):
        between(NOON.date(), NOON.date() - timedelta(days=1), now=NOON)
