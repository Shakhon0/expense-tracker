import os
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db, normalize_url
from app.main import app

# By default the tests use an in-memory SQLite database. Set TEST_POSTGRES_URL to run the
# same tests on PostgreSQL, like the live server (CI does both).
if os.getenv("TEST_POSTGRES_URL"):
    engine = create_engine(normalize_url(os.environ["TEST_POSTGRES_URL"]))
else:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def fresh_db():
    from app.ratelimit import limiter
    limiter.reset()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


def new_client(email="me@example.com", password="secret123"):
    c = TestClient(app)
    r = c.post("/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return c


@pytest.fixture
def client():
    return new_client()


def make_cat(client, name, type_):
    r = client.post("/categories", json={"name": name, "type": type_})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def make_tx(client, amount, type_, day, category_id=None, description=None):
    r = client.post(
        "/transactions",
        json={
            "amount": amount,
            "type": type_,
            "date": day,
            "category_id": category_id,
            "description": description,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_categories_crud_and_duplicates(client):
    cid = make_cat(client, "Еда", "expense")
    assert client.post("/categories", json={"name": "Еда", "type": "expense"}).status_code == 409
    # same name for another type is fine
    make_cat(client, "Еда", "income")
    assert len(client.get("/categories?type=expense").json()) == 1
    assert client.patch(f"/categories/{cid}", json={"name": "Продукты"}).json()["name"] == "Продукты"
    assert client.delete(f"/categories/{cid}").status_code == 204
    assert client.get(f"/categories/{cid}").status_code == 404


def test_transaction_validation(client):
    food = make_cat(client, "Еда", "expense")
    # negative amount
    r = client.post("/transactions", json={"amount": -5, "type": "expense", "date": "2026-11-01"})
    assert r.status_code == 422
    # category type mismatch
    r = client.post(
        "/transactions",
        json={"amount": 100, "type": "income", "date": "2026-11-01", "category_id": food},
    )
    assert r.status_code == 422
    # nonexistent category
    r = client.post(
        "/transactions",
        json={"amount": 100, "type": "expense", "date": "2026-11-01", "category_id": 999},
    )
    assert r.status_code == 422


def test_filtering_sorting_pagination(client):
    food = make_cat(client, "Еда", "expense")
    make_tx(client, 100, "expense", "2026-10-15", food, "Albert")
    make_tx(client, 250.5, "expense", "2026-11-03", food, "Lidl")
    make_tx(client, 30000, "income", "2026-11-05", description="Зарплата")
    make_tx(client, 40, "expense", "2026-11-20", description="Кофе")

    r = client.get("/transactions?date_from=2026-11-01&date_to=2026-11-30").json()
    assert r["total"] == 3

    r = client.get("/transactions?type=expense&category_id=%d" % food).json()
    assert r["total"] == 2

    r = client.get("/transactions?sort=-amount&limit=1").json()
    assert r["items"][0]["amount"] == "30000.00"
    assert r["total"] == 4 and len(r["items"]) == 1

    r = client.get("/transactions?search=lidl").json()
    assert r["total"] == 1

    r = client.get("/transactions?min_amount=50&max_amount=300").json()
    assert r["total"] == 2

    assert client.get("/transactions?date_from=2026-12-01&date_to=2026-11-01").status_code == 422


def test_update_and_delete_transaction(client):
    tx = make_tx(client, 100, "expense", "2026-11-01")
    r = client.patch(f"/transactions/{tx['id']}", json={"amount": 120, "description": "upd"})
    assert r.status_code == 200
    assert r.json()["amount"] == "120.00" and r.json()["description"] == "upd"
    assert client.patch(f"/transactions/{tx['id']}", json={"amount": None}).status_code == 422
    assert client.delete(f"/transactions/{tx['id']}").status_code == 204
    assert client.get(f"/transactions/{tx['id']}").status_code == 404


def test_balance(client):
    make_tx(client, 1000, "income", "2026-10-01")
    make_tx(client, 300.25, "expense", "2026-10-10")
    make_tx(client, 200, "expense", "2026-11-10")

    assert client.get("/stats/balance").json() == {
        "income": "1000.00",
        "expense": "500.25",
        "balance": "499.75",
    }
    r = client.get("/stats/balance?date_from=2026-11-01").json()
    assert r["balance"] == "-200.00"


def test_monthly_stats(client):
    food = make_cat(client, "Еда", "expense")
    rent = make_cat(client, "Аренда", "expense")
    salary = make_cat(client, "Зарплата", "income")
    make_tx(client, 15000, "expense", "2026-11-01", rent)
    make_tx(client, 3000, "expense", "2026-11-10", food)
    make_tx(client, 2000, "expense", "2026-11-20", food)
    make_tx(client, 500, "expense", "2026-11-25")
    make_tx(client, 40000, "income", "2026-11-05", salary)
    make_tx(client, 999, "expense", "2026-10-31", food)  # other month, must be ignored

    s = client.get("/stats/monthly?year=2026&month=11").json()
    assert s["income"] == "40000.00"
    assert s["expense"] == "20500.00"
    assert s["balance"] == "19500.00"
    assert s["transactions_count"] == 5

    cats = s["expenses_by_category"]
    assert [c["category_name"] for c in cats] == ["Аренда", "Еда", "Без категории"]
    assert cats[1]["total"] == "5000.00" and cats[1]["count"] == 2
    assert abs(sum(c["percent"] for c in cats) - 100) < 0.05

    if date.today() > date(2026, 11, 30):
        assert s["daily_avg_expense"] == "683.33"  # 20500 / 30

    assert client.get("/stats/monthly?year=2026&month=13").status_code == 422


def test_trend(client):
    today = date.today()
    make_tx(client, 100, "income", today.isoformat())
    r = client.get("/stats/trend?months=3").json()
    assert len(r) == 3
    assert r[-1]["month"] == f"{today.year}-{today.month:02d}"
    assert r[-1]["income"] == "100.00"


def test_deleting_category_keeps_transactions(client):
    food = make_cat(client, "Еда", "expense")
    tx = make_tx(client, 100, "expense", "2026-11-01", food)
    client.delete(f"/categories/{food}")
    r = client.get(f"/transactions/{tx['id']}").json()
    assert r["category"] is None


def test_daily_stats(client):
    make_tx(client, 100, "expense", "2026-11-03")
    make_tx(client, 50.5, "expense", "2026-11-03")
    make_tx(client, 1000, "income", "2026-11-03")
    make_tx(client, 20, "expense", "2026-11-20")
    make_tx(client, 999, "expense", "2026-12-01")  # other month
    days = client.get("/stats/daily?year=2026&month=11").json()
    assert days == [
        {"date": "2026-11-03", "income": "1000.00", "expense": "150.50", "count": 3},
        {"date": "2026-11-20", "income": "0.00", "expense": "20.00", "count": 1},
    ]


def test_quick_suggestions_and_descriptions(client):
    from datetime import timedelta
    today = date.today()
    d = lambda n: (today - timedelta(days=n)).isoformat()
    cafe = make_cat(client, "Кафе", "expense")
    food = make_cat(client, "Еда", "expense")
    for n, amt in [(5, 89), (3, 95), (1, 99)]:  # coffee 3 times, latest 99
        make_tx(client, amt, "expense", d(n), cafe, "Кофе")
    make_tx(client, 300, "expense", d(2), food, "Lidl")
    make_tx(client, 320, "expense", d(4), food, "lidl ")  # same, different case/spaces
    make_tx(client, 50, "expense", d(200), food, "Old")  # too old
    # created by a recurring rule -> not suggested
    rent = make_cat(client, "Жильё", "expense")
    client.post("/recurring", json={"amount": 12500, "type": "expense", "category_id": rent,
                                    "description": "Аренда", "day_of_month": today.day,
                                    "start_date": today.isoformat()})

    s = client.get("/transactions/suggestions").json()
    assert [(x["description"], x["count"], x["amount"]) for x in s] == [("Кофе", 3, "99.00"), ("Lidl", 2, "300.00")]
    assert s[0]["category"]["name"] == "Кафе"

    descs = client.get("/transactions/descriptions").json()
    assert descs[0] == "Кофе" and "Аренда" in descs
    assert client.get("/transactions/descriptions?q=lid").json() == ["Lidl", "lidl"]  # spaces stripped on save
