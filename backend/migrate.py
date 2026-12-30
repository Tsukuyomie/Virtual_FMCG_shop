"""Create or upgrade the tables in DB_SCHEMA. Safe to run more than once.

    python migrate.py            # apply
    python migrate.py --dry-run  # do everything, print the result, then undo it

Everything runs in one transaction: if any step fails, nothing changes.
No existing sale is deleted, and no price, quantity or total is altered.
"""
import sys

import numpy as np
from sqlalchemy import Connection, text

from catalog import product_type, starter_products
from config import DB_SCHEMA, TIMEZONE

BULK_LOAD = "INITIAL_LOAD"  # store_id of the CSV import: daily totals, not customer orders

TABLES = """
CREATE TABLE IF NOT EXISTS sku_master (
    sku_id TEXT PRIMARY KEY, category TEXT NOT NULL, product_name TEXT NOT NULL,
    base_price NUMERIC(10,2) NOT NULL, unit_cost NUMERIC(10,2)
);
CREATE TABLE IF NOT EXISTS sales_transactions (
    sales_date TIMESTAMPTZ NOT NULL, sku_id TEXT NOT NULL, store_id TEXT,
    units_sold INTEGER NOT NULL, unit_price NUMERIC(10,2) NOT NULL,
    total_price NUMERIC(12,2) NOT NULL, discount NUMERIC(5,2) DEFAULT 0, channel TEXT
);
ALTER TABLE sku_master ADD COLUMN IF NOT EXISTS unit_cost NUMERIC(10,2);
ALTER TABLE sku_master ADD COLUMN IF NOT EXISTS product_type TEXT;
ALTER TABLE sales_transactions ADD COLUMN IF NOT EXISTS order_id BIGINT;
ALTER TABLE sales_transactions ADD COLUMN IF NOT EXISTS unit_cost NUMERIC(10,2);
CREATE SEQUENCE IF NOT EXISTS order_id_seq;
CREATE TABLE IF NOT EXISTS inventory (
    sku_id TEXT PRIMARY KEY, on_hand INTEGER NOT NULL, reorder_point INTEGER NOT NULL,
    order_up_to INTEGER NOT NULL, lead_time_days INTEGER NOT NULL,
    on_order INTEGER NOT NULL DEFAULT 0, eta TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS simulator_lease (
    id INTEGER PRIMARY KEY, holder TEXT NOT NULL, expires TIMESTAMPTZ NOT NULL
);
"""

# Items of one basket were saved milliseconds apart, so a gap of over 2 seconds
# between consecutive rows marks the next customer.
BACKFILL_ORDERS = """
WITH gaps AS (
    SELECT ctid AS row_id, sales_date,
           CASE WHEN sales_date - LAG(sales_date) OVER (ORDER BY sales_date, ctid)
                     <= INTERVAL '2 seconds' THEN 0 ELSE 1 END AS starts_order
    FROM sales_transactions
    WHERE order_id IS NULL AND store_id IS DISTINCT FROM :bulk
), numbered AS (
    SELECT row_id, SUM(starts_order) OVER (ORDER BY sales_date, row_id) AS n FROM gaps
)
UPDATE sales_transactions s
SET order_id = n + (SELECT COALESCE(MAX(order_id), 0) FROM sales_transactions)
FROM numbered WHERE s.ctid = numbered.row_id
"""

VIEW = """
CREATE VIEW order_lines AS
SELECT s.order_id, s.sales_date, s.sales_date AT TIME ZONE '{tz}' AS local_time,
       s.sku_id, m.product_name, m.product_type, m.category,
       s.units_sold AS units, s.total_price::numeric AS revenue, s.discount,
       (s.units_sold * COALESCE(s.unit_cost, m.unit_cost))::numeric AS cost
FROM sales_transactions s JOIN sku_master m USING (sku_id)
WHERE s.order_id IS NOT NULL
"""


def column_type(conn: Connection, table: str, column: str) -> str:
    return conn.execute(text(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = :t AND column_name = :c"
    ), {"t": table, "c": column}).scalar_one()


def migrate(conn: Connection) -> dict:
    conn.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{DB_SCHEMA}"'))
    conn.execute(text("DROP VIEW IF EXISTS order_lines"))
    for statement in TABLES.split(";"):
        if statement.strip():
            conn.execute(text(statement))
    conn.execute(text("LOCK TABLE sales_transactions IN SHARE ROW EXCLUSIVE MODE"))

    duplicates = conn.execute(text(
        "SELECT COUNT(*) FROM (SELECT 1 FROM sku_master GROUP BY sku_id HAVING COUNT(*) > 1) d"
    )).scalar_one()
    if duplicates:
        raise SystemExit(
            f"{duplicates} product codes appear more than once in sku_master, which would "
            "double-count their sales. Remove the duplicates, then run this again."
        )

    # Old dates were text or had no zone. The server that wrote them ran on UTC.
    if column_type(conn, "sales_transactions", "sales_date") != "timestamp with time zone":
        conn.execute(text(
            "ALTER TABLE sales_transactions ALTER COLUMN sales_date TYPE TIMESTAMPTZ "
            "USING sales_date::timestamp AT TIME ZONE 'UTC'"
        ))
    if column_type(conn, "sales_transactions", "discount") not in ("numeric", "double precision"):
        conn.execute(text(
            "ALTER TABLE sales_transactions ALTER COLUMN discount TYPE NUMERIC(5,2) "
            "USING discount::numeric"
        ))

    if not conn.execute(text("SELECT EXISTS (SELECT 1 FROM sku_master)")).scalar_one():
        conn.execute(text(
            "INSERT INTO sku_master (sku_id, category, product_name, product_type, base_price, "
            "unit_cost) VALUES (:sku_id, :category, :product_name, :product_type, :base_price, "
            ":unit_cost)"
        ), starter_products(np.random.default_rng(42)))
    # Only where the cost is unknown: assume the 25% margin the old dashboard used.
    conn.execute(text(
        "UPDATE sku_master SET unit_cost = base_price * 0.75 WHERE unit_cost IS NULL"))
    untyped = conn.execute(text(
        "SELECT sku_id, product_name FROM sku_master WHERE product_type IS NULL")).all()
    if untyped:
        conn.execute(text("UPDATE sku_master SET product_type = :t WHERE sku_id = :s"),
                     [{"s": s, "t": product_type(n)} for s, n in untyped])

    filled = conn.execute(text(BACKFILL_ORDERS), {"bulk": BULK_LOAD}).rowcount
    conn.execute(text(
        "SELECT setval('order_id_seq', GREATEST((SELECT COALESCE(MAX(order_id), 0) "
        "FROM sales_transactions), (SELECT last_value FROM order_id_seq)) + 1, false)"))

    conn.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_sku_master_sku ON sku_master (sku_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_sales_order_date ON sales_transactions "
                      "(sales_date) WHERE order_id IS NOT NULL"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_sales_sku_date ON sales_transactions "
                      "(sku_id, sales_date) WHERE order_id IS NOT NULL"))
    conn.execute(text(VIEW.format(tz=TIMEZONE)))

    row = conn.execute(text(
        "SELECT (SELECT COUNT(*) FROM sku_master) AS products, "
        "(SELECT COUNT(*) FROM sales_transactions) AS sales_rows, "
        "(SELECT COUNT(DISTINCT order_id) FROM sales_transactions) AS orders"
    )).mappings().one()
    return dict(row) | {"rows_given_an_order_id": filled}


if __name__ == "__main__":
    from database import engine

    with engine.connect() as connection:
        result = migrate(connection)
        for key, value in result.items():
            print(f"{key.replace('_', ' '):>24}: {value:,}")
        if "--dry-run" in sys.argv:
            connection.rollback()
            print("Dry run: nothing was saved.")
        else:
            connection.commit()
            print("Database is ready.")
