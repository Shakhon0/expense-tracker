"""Voice and one-line entry: a phrase becomes a draft operation, nothing is saved until confirmed."""

from datetime import date
from decimal import Decimal

import pytest

from app.core.dates import today
from app.services.phrase import parse

DAY = date(2026, 12, 24)


@pytest.mark.parametrize(
    ("text", "kind", "amount", "currency", "day", "description"),
    [
        ("сегодня купил кофе в Старбаксе 150 крон", "expense", "150", "CZK", DAY, "Кофе в Старбаксе"),
        ("вчера такси 12 долларов", "expense", "12", "USD", date(2026, 12, 23), "Такси"),
        ("позавчера потратил 89,90 kč на продукты", "expense", "89.90", "CZK", date(2026, 12, 22), "Продукты"),
        ("Lidl 1 250,50", "expense", "1250.50", None, None, "Lidl"),
        ("зарплата 30 тысяч", "income", "30000", None, None, "Зарплата"),
        ("получил аванс 15 000 на карту", "income", "15000", None, None, "Аванс"),
        ("купил кроссовки за 2,5 тыс", "expense", "2500", None, None, "Кроссовки"),
        ("20.12 аренда 18000", "expense", "18000", None, date(2026, 12, 20), "Аренда"),
        ("ужин 1200 евро", "expense", "1200", "EUR", None, "Ужин"),
        ("yesterday taxi $12", "expense", "12", "USD", date(2026, 12, 23), "Taxi"),
        ("кофе, 79", "expense", "79", None, None, "Кофе"),
        ("dnes káva ve Starbucks 150 korun", "expense", "150", "CZK", DAY, "Káva ve Starbucks"),
        ("včera jsem koupil lístek za 40 Kč", "expense", "40", "CZK", date(2026, 12, 23), "Lístek"),
        ("výplata 30 tisíc", "income", "30000", None, None, "Výplata"),
    ],
)
def test_phrases(text, kind, amount, currency, day, description):
    d = parse(text, DAY)
    assert d.type == kind
    assert d.amount == Decimal(amount)
    assert d.currency == currency
    assert d.date == day
    assert d.description == description


def test_a_phrase_without_a_number_is_not_understood():
    assert parse("купил кофе", DAY).amount is None


def test_a_date_in_the_future_means_last_year():
    assert parse("28.12 подарок 500", DAY).date == date(2025, 12, 28)


def _cat(client, name, kind="expense"):
    return client.post("/categories", json={"name": name, "type": kind}).json()["id"]


def test_endpoint_picks_a_fitting_category_and_saves_nothing(client):
    cafe = _cat(client, "Кафе и рестораны")
    _cat(client, "Транспорт")
    r = client.post("/transactions/parse", json={"text": "сегодня купил кофе в Старбаксе 150 крон"})
    assert r.status_code == 200
    d = r.json()
    assert d["understood"] is True
    assert (d["type"], Decimal(d["amount"]), d["currency"], d["date"]) == (
        "expense",
        Decimal("150"),
        "CZK",
        today().isoformat(),
    )
    assert d["category_id"] == cafe
    assert client.get("/transactions").json()["total"] == 0


def test_endpoint_remembers_the_category_used_before_for_a_merchant(client):
    fun = _cat(client, "Развлечения")
    _cat(client, "Еда и продукты")
    client.post(
        "/transactions",
        json={
            "amount": "300",
            "type": "expense",
            "date": today().isoformat(),
            "description": "Бардак",
            "category_id": fun,
        },
    )
    d = client.post("/transactions/parse", json={"text": "бардак 450"}).json()
    assert d["category_id"] == fun


def test_endpoint_defaults_to_the_main_currency_and_today(client):
    client.patch("/auth/settings", json={"base_currency": "USD"})
    d = client.post("/transactions/parse", json={"text": "обед 12"}).json()
    assert d["currency"] == "USD"
    assert d["date"] == today().isoformat()


def test_endpoint_needs_a_login():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).post("/transactions/parse", json={"text": "кофе 79"}).status_code == 401


@pytest.mark.parametrize(
    ("text", "category"),
    [("káva 79", "Jídlo a potraviny"), ("lékárna 240", "Zdraví"), ("tramvaj 40", "Doprava"), ("nájem 9500", "Bydlení")],
)
def test_czech_phrases_find_czech_categories(client, text, category):
    ids = {name: _cat(client, name) for name in ("Zábava", "Jídlo a potraviny", "Zdraví", "Doprava", "Bydlení")}
    assert client.post("/transactions/parse", json={"text": text}).json()["category_id"] == ids[category]
