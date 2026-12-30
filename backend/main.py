import asyncio
import logging
import threading
import time
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

import analytics
import ask as questions
import forecasting
from catalog import CATEGORIES
from config import ALLOWED_ORIGINS, RUN_SIMULATOR, TIMEZONE, TZ
from database import engine
from periods import Period, parse_period
from simulator import run_simulation
from websocket_manager import manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(run_simulation()) if RUN_SIMULATOR else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="FMCG Pulse API", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET"])


@app.exception_handler(SQLAlchemyError)
def database_error(_, error: SQLAlchemyError):
    """Say that something is wrong instead of showing zero sales."""
    logger.error("Database error: %s", error)
    missing = "order_lines" in str(error) or "inventory" in str(error)
    detail = ("The database needs upgrading: run migrate.py." if missing
              else "The database is unavailable.")
    return JSONResponse({"detail": detail}, status_code=503)


@app.exception_handler(ValueError)
def bad_request(_, error: ValueError):
    return JSONResponse({"detail": str(error)}, status_code=422)


_cache: dict = {}
_cache_lock = threading.Lock()


def cached(seconds: float, function, *args, key=None):
    """Run function(connection, *args), reusing a recent result."""
    key, now = (function.__qualname__, key or args), time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    with engine.connect() as conn:
        result = function(conn, *args)
    with _cache_lock:
        if len(_cache) > 300:
            _cache.clear()
        _cache[key] = (now + seconds, result)
    return result


def freshness(period: Period) -> float:
    """Seconds a result may be reused. One more sale barely moves a long period."""
    return 1 if period.days <= 2 else 15 if period.days <= 7 else 120


def known(category: str | None) -> str | None:
    if category and category not in CATEGORIES:
        raise ValueError(f"Unknown category '{category}'.")
    return category or None


@app.get("/")
def home():
    return {"status": "online", "docs": "/docs", "timezone": TIMEZONE}


@app.get("/health")
def health():
    with engine.connect() as conn:
        last = conn.execute(text("SELECT MAX(sales_date) FROM order_lines")).scalar()
    return {"status": "ok", "last_sale": last, "time": datetime.now(TZ)}


@app.get("/overview")
def overview(range: str = "today", start: date | None = None, end: date | None = None,
             category: str | None = None):
    period, category = parse_period(range, start, end), known(category)
    return cached(freshness(period), analytics.overview, period, category,
                  key=(period.start, period.end.date(), category))


@app.get("/products")
def products(range: str = "today", start: date | None = None, end: date | None = None,
             category: str | None = None):
    period, category = parse_period(range, start, end), known(category)
    return cached(freshness(period), analytics.products, period, category,
                  key=(period.start, period.end.date(), category))


@app.get("/recent")
def recent(limit: int = Query(12, ge=1, le=50)):
    with engine.connect() as conn:
        return analytics.rows(conn, """
            SELECT order_id, MIN(sales_date) AS time, SUM(revenue)::float AS total,
                   json_agg(json_build_object('name', product_name, 'units', units,
                                              'category', category)) AS items
            FROM order_lines WHERE order_id IN (
                SELECT order_id FROM (SELECT order_id, MAX(sales_date) AS t FROM order_lines
                    WHERE sales_date > NOW() - INTERVAL '2 days' GROUP BY order_id) latest
                ORDER BY t DESC LIMIT :limit)
            GROUP BY order_id ORDER BY time DESC
        """, limit=limit)


@app.get("/busy-hours")
def busy_hours(category: str | None = None):
    return cached(600, analytics.busy_hours, known(category))


@app.get("/inventory")
def inventory(category: str | None = None):
    return cached(60, forecasting.inventory, known(category))


@app.get("/forecast")
def forecast(category: str | None = None):
    return cached(600, forecasting.forecast, known(category))


@app.get("/bought-together")
def bought_together():
    return cached(1800, analytics.bought_together)


@app.get("/anomalies")
def anomalies():
    return cached(1800, analytics.anomalies)


@app.get("/ask")
def ask(q: str = Query(min_length=2, max_length=200)):
    return cached(60, questions.answer, q)


@app.websocket("/ws")
async def live(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)
