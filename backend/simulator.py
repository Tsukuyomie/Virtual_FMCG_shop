"""Runs the shop live in the background and tells open dashboards about each sale."""
import asyncio
import logging
from datetime import datetime

from sqlalchemy import text

from config import CATCHUP_DAYS, TZ
from database import engine
from store import fill_gap, load_shop, save_orders, save_stock
from websocket_manager import manager

logger = logging.getLogger("simulator")
LOCK_ID = 748_201  # one simulator at a time, even if several servers are running


def sale_message(shop, order_id: int, order: list[dict]) -> dict:
    products = {p["sku_id"]: p for p in shop.products}
    return {
        "type": "SALE", "order_id": order_id, "time": order[0]["sales_date"].isoformat(),
        "total": round(sum(line["total_price"] for line in order), 2),
        "items": [{"name": products[line["sku_id"]]["product_name"],
                   "category": products[line["sku_id"]]["category"],
                   "units": line["units_sold"]} for line in order],
    }


def serve_one(conn, shop) -> dict | None:
    order = shop.serve_customer(datetime.now(TZ))
    order_ids = save_orders(conn, [order] if order else [])
    save_stock(conn, shop, {line["sku_id"] for line in order})
    conn.commit()
    return sale_message(shop, order_ids[0], order) if order else None


async def trade() -> None:
    # The lock belongs to this connection, so losing the connection releases it.
    conn = await asyncio.to_thread(engine.connect)
    try:
        locked = (await asyncio.to_thread(
            conn.execute, text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID})).scalar()
        conn.commit()
        if not locked:
            logger.info("Another server is running the simulator; waiting.")
            await asyncio.sleep(30)
            return
        added = await asyncio.to_thread(fill_gap, conn, CATCHUP_DAYS)
        logger.info("Caught up on %s orders", added)
        await manager.broadcast({"type": "REFRESH"})
        shop = await asyncio.to_thread(load_shop, conn)
        while True:
            await asyncio.sleep(shop.seconds_to_next(datetime.now(TZ)))
            message = await asyncio.to_thread(serve_one, conn, shop)
            if message:
                await manager.broadcast(message)
    finally:
        # Close for real: returning it to the pool would keep the lock.
        conn.invalidate()
        conn.close()


async def run_simulation() -> None:
    while True:
        try:
            await trade()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Simulator stopped; retrying in 15 seconds")
            await asyncio.sleep(15)
