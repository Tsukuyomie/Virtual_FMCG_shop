from datetime import datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from ask import money
from config import TZ
from migrate import migrate
from store import fill_gap


@pytest.fixture
def client(conn):
    import main
    migrate(conn)
    conn.commit()
    fill_gap(conn, 50, datetime.now(TZ), np.random.default_rng(5))
    main._cache.clear()
    return TestClient(main.app)


def test_every_page_loads(client):
    for path in ("/", "/health", "/overview?range=7d", "/overview?range=30d&category=Dairy",
                 "/products?range=7d", "/recent", "/busy-hours", "/inventory", "/forecast",
                 "/forecast?category=Snacks", "/bought-together", "/anomalies"):
        assert client.get(path).status_code == 200, path
    assert client.get("/forecast").json()["ready"] is True


def test_bad_input_is_explained(client):
    for path in ("/overview?range=x", "/overview?category=x", "/overview?start=2026-01-01"):
        assert client.get(path).status_code == 422, path


@pytest.mark.parametrize("question, metric, understood", [
    ("Top 5 products by profit last week", "profit", "Profit by product, last week"),
    ("which hour is busiest", "orders", "Orders by hour, the last 30 days"),
    ("How did Dairy sell yesterday?", "revenue", "Revenue in Dairy, yesterday"),
    ("lowest margin category in the last 14 days", "margin", "Margin by category, the last 14 days"),
    ("what should i reorder", "units_to_order", "Restocking advice"),
    ("forecast for snacks", "revenue", "Revenue forecast in Snacks"),
    ("what is bought with green tea", "confidence", "Products bought together, last 90 days"),
])
def test_questions(client, question, metric, understood):
    result = client.get("/ask", params={"q": question}).json()
    assert (result["metric"], result["understood"]) == (metric, understood)


def test_top_n_and_order(client):
    values = [r["value"] for r in client.get(
        "/ask", params={"q": "worst 3 products by revenue this month"}).json()["rows"]]
    assert len(values) == 3 and values == sorted(values)


def test_hourly_averages_match_the_database(client, conn):
    result = client.get("/ask", params={"q": "orders by hour last 10 days"}).json()["rows"]
    end = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    total = conn.execute(text(
        "SELECT COUNT(DISTINCT order_id) FROM order_lines WHERE sales_date >= :a AND sales_date < :b"),
        {"a": end - timedelta(days=9), "b": end}).scalar()
    assert sum(r["value"] for r in result) == pytest.approx(total / 9, abs=0.2)


def test_unknown_question_gets_examples(client):
    assert client.get("/ask", params={"q": "tell me a joke"}).json()["examples"]


def test_database_problem_is_an_error_not_zero_sales(client, conn):
    conn.execute(text("DROP VIEW order_lines"))
    conn.commit()
    response = client.get("/overview")
    assert response.status_code == 503 and "migrate.py" in response.json()["detail"]


def test_rupees_use_indian_grouping():
    assert [money(v) for v in (0, 999, 1234, 1234567, -50000)] == \
        ["₹0", "₹999", "₹1,234", "₹12,34,567", "-₹50,000"]
