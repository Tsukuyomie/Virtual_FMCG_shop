from datetime import date, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import text

import simulation
from catalog import starter_products
from config import TZ
from migrate import migrate
from simulation import Shop
from store import fill_gap, fill_history

NOW = datetime(2026, 3, 11, 12, 0, tzinfo=TZ)


@pytest.fixture
def busy_shop():
    return Shop(starter_products(np.random.default_rng(1)), {}, np.random.default_rng(2))


def test_never_sells_more_than_it_has(busy_shop):
    for minute in range(20_000):
        busy_shop.serve_customer(NOW + timedelta(minutes=minute))
    assert min(s["on_hand"] for s in busy_shop.stock.values()) >= 0


def test_weekend_and_festival_demand():
    monday, saturday, diwali = date(2026, 6, 15), date(2026, 6, 20), date(2026, 11, 8)
    assert simulation.day_factor(saturday) > simulation.day_factor(monday)
    assert simulation.day_factor(diwali) > simulation.day_factor(saturday)


def test_empty_shelf_sells_nothing_until_delivery(busy_shop):
    for item in busy_shop.stock.values():
        item.update(on_hand=0, on_order=50, eta=NOW + timedelta(days=1))
    assert busy_shop.serve_customer(NOW) == []
    assert busy_shop.serve_customer(NOW + timedelta(days=2)) != []


def test_gap_is_filled_once(conn):
    migrate(conn)
    conn.commit()
    added = fill_gap(conn, 2, NOW, np.random.default_rng(3))
    assert 1200 < added < 2800
    first, last = conn.execute(text("SELECT MIN(sales_date), MAX(sales_date) FROM order_lines")).one()
    assert NOW - timedelta(days=2) <= first and last < NOW
    assert fill_gap(conn, 2, last) == 0


def test_patchy_history_is_completed_and_old_sales_are_kept(shop):
    visits = [NOW - timedelta(days=d, hours=3) for d in (1, 4, 9)]
    for i, when in enumerate(visits):
        shop.sell(900_000 + i, when, ("M", 1, 50))
    shop.execute(text("SELECT setval('order_id_seq', 900010)"))
    assert fill_history(shop, 10, NOW, np.random.default_rng(4)) > 5000
    kept = shop.execute(text("SELECT COUNT(*) FROM order_lines WHERE order_id IN (900000, 900001, 900002)"))
    assert kept.scalar() == 3
    per_day = shop.execute(text("SELECT COUNT(DISTINCT order_id) FROM order_lines WHERE sales_date > :s "
                                "GROUP BY local_time::date ORDER BY local_time::date"),
                           {"s": NOW - timedelta(days=10)}).scalars().all()
    assert min(per_day[1:-1]) > 300  # no nearly empty days left
    assert fill_history(shop, 10, NOW) == 0
