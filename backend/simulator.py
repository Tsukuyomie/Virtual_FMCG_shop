"""Runs the shop live in the background and tells open dashboards about each sale."""
import asyncio
import logging
import uuid
from contextlib import suppress
from datetime import datetime

from sqlalchemy import text

from config import CATCHUP_DAYS, DB_SCHEMA, HISTORY_DAYS, TZ
from database import engine
from migrate import migrate
from store import fill_gap, fill_history, load_shop, save_orders, save_stock
from websocket_manager import manager

logger = logging.getLogger("simulator")
SETUP_LOCK = 748_201
SERVER = uuid.uuid4().hex  # one simulator at a time, even if several servers are running


def sale_message(shop, order_id: int, order: list[dict]) -> dict:
    products = {p["sku_id"]: p for p in shop.products}
    return {
        "type": "SALE", "order_id": order_id, "time": order[0]["sales_date"].isoformat(),
        "total": round(sum(line["total_price"] for line in order), 2),
        "items": [{"name": products[line["sku_id"]]["product_name"],
                   "category": products[line["sku_id"]]["category"],
                   "units": line["units_sold"]} for line in order],
    }


def set_up() -> int | None:
    """First start: create the tables and a history. Everything is saved at once
    or not at all. Returns None if the shop already exists."""
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": SETUP_LOCK})
        exists = conn.execute(text("SELECT to_regclass(:view)"),
                              {"view": f'"{DB_SCHEMA}".order_lines'}).scalar()
        if exists:
            return None
        migrate(conn)
        return fill_history(conn, HISTORY_DAYS, commit=False)


def hold_lease(seconds: int) -> bool:
    """Become, or stay, the one server that runs the simulator."""
    with engine.begin() as conn:
        return conn.execute(text("""
            INSERT INTO simulator_lease (id, holder, expires)
            VALUES (1, :me, NOW() + :s * INTERVAL '1 second')
            ON CONFLICT (id) DO UPDATE SET holder = EXCLUDED.holder, expires = EXCLUDED.expires
            WHERE simulator_lease.holder = :me OR simulator_lease.expires < NOW()
            RETURNING 1
        """), {"me": SERVER, "s": seconds}).scalar() is not None


def release_lease() -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM simulator_lease WHERE holder = :me"), {"me": SERVER})


def catch_up():
    with engine.connect() as conn:
        added = fill_gap(conn, CATCHUP_DAYS)
        return added, load_shop(conn)


def serve_one(shop) -> dict | None:
    order = shop.serve_customer(datetime.now(TZ))
    with engine.begin() as conn:
        order_ids = save_orders(conn, [order] if order else [])
        save_stock(conn, shop, {line["sku_id"] for line in order})
    return sale_message(shop, order_ids[0], order) if order else None


async def trade() -> None:
    if not await asyncio.to_thread(hold_lease, 300):
        logger.info("Another server is running the simulator; waiting.")
        await asyncio.sleep(20)
        return
    added, shop = await asyncio.to_thread(catch_up)
    logger.info("Caught up on %s orders", added)
    await manager.broadcast({"type": "REFRESH"})
    while True:
        wait = shop.seconds_to_next(datetime.now(TZ))
        while wait > 0:
            if not await asyncio.to_thread(hold_lease, 60):
                return
            await asyncio.sleep(min(wait, 20))
            wait -= 20
        message = await asyncio.to_thread(serve_one, shop)
        if message:
            await manager.broadcast(message)


async def run_simulation() -> None:
    ready = False
    try:
        while True:
            try:
                if not ready:
                    created = await asyncio.to_thread(set_up)
                    if created is not None:
                        logger.info("Opened a new shop with %s past orders", created)
                    ready = True
                await trade()
            except Exception:
                logger.exception("Simulator stopped; retrying in 15 seconds")
                await asyncio.sleep(15)
    finally:
        with suppress(Exception):
            release_lease()
