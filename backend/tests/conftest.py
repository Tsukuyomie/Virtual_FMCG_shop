"""Tests need an empty PostgreSQL database that they may wipe:

    TEST_DATABASE_URL=postgresql://postgres@localhost:5432/fmcg_test pytest
"""
import os

import pytest
from sqlalchemy import text

url = os.getenv("TEST_DATABASE_URL", "")
if "test" not in url.rsplit("/", 1)[-1]:
    pytest.exit("Set TEST_DATABASE_URL to a database whose name contains 'test'.", returncode=2)
os.environ["DATABASE_URL"] = url
os.environ["RUN_SIMULATOR"] = "0"


@pytest.fixture
def conn():
    """An empty database for each test."""
    from database import engine
    with engine.connect() as c:
        c.execute(text("DROP VIEW IF EXISTS order_lines"))
        c.execute(text("DROP TABLE IF EXISTS sku_master, sales_transactions, inventory"))
        c.execute(text("DROP SEQUENCE IF EXISTS order_id_seq"))
        c.commit()
        yield c


@pytest.fixture
def shop(conn):
    """Two products and a few orders whose totals are easy to work out by hand."""
    from migrate import migrate
    conn.execute(text("CREATE TABLE sku_master (sku_id TEXT, category TEXT, product_name TEXT, "
                      "base_price NUMERIC, unit_cost NUMERIC)"))
    conn.execute(text("INSERT INTO sku_master VALUES "
                      "('M', 'Dairy', 'PureDairy Fresh Milk - Toned', 50, 30), "
                      "('C', 'Snacks', 'Crunch Potato Chips - Masala', 20, 15)"))
    migrate(conn)
    conn.commit()

    def sell(order_id, when, *lines):
        for sku, units, total in lines:
            conn.execute(text(
                "INSERT INTO sales_transactions (order_id, sales_date, sku_id, store_id, units_sold, "
                "unit_price, total_price) VALUES (:o, :w, :s, 'STORE_MAIN', :u, :p, :t)"),
                {"o": order_id, "w": when, "s": sku, "u": units, "p": total / units, "t": total})
        conn.commit()
    conn.sell = sell
    return conn
