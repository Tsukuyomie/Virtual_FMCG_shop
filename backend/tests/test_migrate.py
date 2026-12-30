from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from migrate import migrate


def old_database(conn):
    conn.execute(text("CREATE TABLE sku_master (sku_id TEXT, category TEXT, product_name TEXT, "
                      "base_price FLOAT, unit_cost FLOAT)"))
    conn.execute(text("CREATE TABLE sales_transactions (sales_date TEXT, sku_id TEXT, store_id TEXT, "
                      "units_sold INT, unit_price FLOAT, total_price FLOAT, discount INT, channel TEXT)"))
    conn.execute(text("INSERT INTO sku_master VALUES ('A','Dairy','Alpine Fresh Milk - Diet',50,30),"
                      "('B','Snacks','Puffo Corn Puffs - Masala',20,12)"))
    start = datetime(2026, 2, 1, 20, 0)  # 01:30 the next day in India
    sales = [("2025-01-01", "A", "INITIAL_LOAD")]
    for customer, basket in enumerate(["AB", "A", "BA"]):
        for i, sku in enumerate(basket):
            when = start + timedelta(seconds=45 * customer, milliseconds=4 * i)
            sales.append((str(when), sku, "STORE_MAIN"))
    conn.execute(text("INSERT INTO sales_transactions VALUES (:d, :s, :st, 1, 50, 50, 0, 'Retail')"),
                 [{"d": d, "s": s, "st": st} for d, s, st in sales])
    conn.commit()


def test_rebuilds_baskets_and_keeps_every_sale(conn):
    old_database(conn)
    result = migrate(conn)
    assert (result["sales_rows"], result["orders"]) == (6, 3)
    sizes = conn.execute(text("SELECT COUNT(*) FROM order_lines GROUP BY order_id ORDER BY order_id"))
    assert sizes.scalars().all() == [2, 1, 2]
    # Daily totals from the CSV import are kept, but are not customer orders.
    assert conn.execute(text("SELECT COUNT(*) FROM sales_transactions WHERE order_id IS NULL")).scalar() == 1


def test_times_become_indian_time(conn):
    old_database(conn)
    migrate(conn)
    first = conn.execute(text("SELECT MIN(local_time) FROM order_lines")).scalar()
    assert first == datetime(2026, 2, 2, 1, 30)


def test_running_twice_changes_nothing(conn):
    old_database(conn)
    first = migrate(conn)
    second = migrate(conn)
    assert second["rows_given_an_order_id"] == 0
    assert second["orders"] == first["orders"]


def test_refuses_duplicate_products(conn):
    old_database(conn)
    conn.execute(text("INSERT INTO sku_master SELECT * FROM sku_master WHERE sku_id = 'A'"))
    with pytest.raises(SystemExit, match="more than once"):
        migrate(conn)


def test_new_database_gets_products(conn):
    assert migrate(conn)["products"] == 125
