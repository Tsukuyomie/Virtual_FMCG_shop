"""Moves the simulated shop's sales and stock in and out of the database."""
from datetime import datetime, timedelta

from sqlalchemy import Connection, column, insert, table, text

from config import TZ
from simulation import Shop

SALES = table("sales_transactions", *map(column, (
    "order_id", "sales_date", "sku_id", "store_id", "units_sold", "unit_price",
    "total_price", "discount", "channel", "unit_cost")))
STOCK_FIELDS = ("on_hand", "reorder_point", "order_up_to", "lead_time_days", "on_order", "eta")


def load_shop(conn: Connection, rng=None) -> Shop:
    products = [dict(r) for r in conn.execute(text(
        "SELECT sku_id, category, product_name, product_type, base_price, unit_cost "
        "FROM sku_master ORDER BY sku_id")).mappings()]
    stock = {r["sku_id"]: {f: r[f] for f in STOCK_FIELDS}
             for r in conn.execute(text("SELECT * FROM inventory")).mappings()}
    return Shop(products, stock, rng)


def save_orders(conn: Connection, orders: list[list[dict]]) -> list[int]:
    if not orders:
        return []
    ids = list(conn.execute(text(
        "SELECT nextval('order_id_seq') FROM generate_series(1, :n)"), {"n": len(orders)}
    ).scalars())
    conn.execute(insert(SALES), [
        {"order_id": oid, **line} for oid, order in zip(ids, orders) for line in order])
    return ids


def save_stock(conn: Connection, shop: Shop, skus=None) -> None:
    skus = list(shop.stock) if skus is None else list(skus)
    if skus:
        fields = ", ".join(STOCK_FIELDS)
        values = ", ".join(f":{f}" for f in STOCK_FIELDS)
        updates = ", ".join(f"{f} = EXCLUDED.{f}" for f in STOCK_FIELDS)
        conn.execute(text(
            f"INSERT INTO inventory (sku_id, {fields}) VALUES (:sku_id, {values}) "
            f"ON CONFLICT (sku_id) DO UPDATE SET {updates}"
        ), [{"sku_id": s, **shop.stock[s]} for s in skus])


def simulate(conn: Connection, shop: Shop, spans: list[tuple[datetime, datetime]],
             commit=True) -> int:
    """Trade through each span of time in turn and save the result."""
    total, batch = 0, []
    for start, end in spans:
        for when in shop.arrivals(start, end):
            order = shop.serve_customer(when)
            if order:
                batch.append(order)
                total += 1
            if len(batch) >= 2000:
                save_orders(conn, batch)
                batch = []
    save_orders(conn, batch)
    save_stock(conn, shop)
    if commit:
        conn.commit()
    return total


def fill_gap(conn: Connection, max_days: float, now: datetime | None = None, rng=None) -> int:
    """Add the orders missed since the last one, up to max_days ago."""
    now = now or datetime.now(TZ)
    earliest = now - timedelta(days=max_days)
    last = conn.execute(text(
        "SELECT MAX(sales_date) FROM sales_transactions WHERE order_id IS NOT NULL")).scalar()
    return simulate(conn, load_shop(conn, rng), [(max(last, earliest) if last else earliest, now)])


def fill_history(conn: Connection, days: float, now: datetime | None = None, rng=None,
                 quiet=timedelta(hours=2), commit=True) -> int:
    """Add orders wherever the last `days` have over two hours without a sale.

    A server that sleeps between visits leaves a patchy history that no forecast
    can use. Existing sales are kept; stock levels start again.
    """
    now = now or datetime.now(TZ)
    start = now - timedelta(days=days)
    times = conn.execute(text(
        "SELECT DISTINCT sales_date FROM sales_transactions "
        "WHERE order_id IS NOT NULL AND sales_date > :start AND sales_date < :now ORDER BY 1"),
        {"start": start, "now": now}).scalars().all()
    marks = [start, *times, now]
    spans = [(a, b) for a, b in zip(marks, marks[1:]) if b - a > quiet]
    if not spans:
        return 0
    shop = load_shop(conn, rng)
    return simulate(conn, Shop(shop.products, {}, shop.rng), spans, commit)
