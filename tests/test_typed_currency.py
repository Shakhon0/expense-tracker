"""Forms work in the main currency: an amount typed in it is converted to the account's currency.

The account keeps its real currency (a Czech card stays in crowns), so switching the main
currency back and forth only changes how things are shown, never what is stored."""

from decimal import Decimal

import pytest

from app.core.dates import today
from app.services import rates

DAILY = f"{today():%d %b %Y} #238\nCountry|Currency|Amount|Code|Rate\nEMU|euro|1|EUR|25.000\nUSA|dollar|1|USD|20.000\n"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(rates, "_download", lambda url: DAILY)


@pytest.fixture
def usd_user(client):
    """Main currency: dollars. The default account «Основной» is in crowns."""
    assert client.patch("/auth/settings", json={"base_currency": "USD"}).status_code == 200
    return client


def _items(client):
    data = client.get("/transactions").json()
    return data if isinstance(data, list) else data["items"]


def test_expense_typed_in_dollars_lands_in_crowns(usd_user):
    r = usd_user.post(
        "/transactions",
        json={"amount": "10", "currency": "USD", "type": "expense", "date": today().isoformat()},
    )
    assert r.status_code == 201
    t = r.json()
    assert t["account"]["currency"] == "CZK"
    assert Decimal(t["amount"]) == Decimal("200.00")  # 10 $ × 20 Kč
    assert Decimal(t["amount_base"]) == Decimal("10.00")  # exactly what was typed, no rounding trip


def test_without_currency_the_amount_is_in_the_accounts_currency(usd_user):
    t = usd_user.post("/transactions", json={"amount": "200", "type": "expense", "date": today().isoformat()}).json()
    assert Decimal(t["amount"]) == Decimal("200.00")
    assert Decimal(t["amount_base"]) == Decimal("10.00")


def test_switching_the_main_currency_back_shows_crowns_again(usd_user):
    usd_user.post(
        "/transactions", json={"amount": "10", "currency": "USD", "type": "income", "date": today().isoformat()}
    )
    assert usd_user.patch("/auth/settings", json={"base_currency": "CZK"}).status_code == 200
    [t] = _items(usd_user)
    assert Decimal(t["amount"]) == Decimal("200.00")
    assert Decimal(t["amount_base"]) == Decimal("200.00")


def test_editing_the_amount_in_dollars(usd_user):
    t = usd_user.post("/transactions", json={"amount": "200", "type": "expense", "date": today().isoformat()}).json()
    r = usd_user.patch(f"/transactions/{t['id']}", json={"amount": "5", "currency": "USD"})
    assert r.status_code == 200
    assert Decimal(r.json()["amount"]) == Decimal("100.00")
    assert Decimal(r.json()["amount_base"]) == Decimal("5.00")
    # a change without a new amount keeps the stored crowns as they are
    r = usd_user.patch(f"/transactions/{t['id']}", json={"description": "обед", "currency": "USD"})
    assert Decimal(r.json()["amount"]) == Decimal("100.00")


def test_transfer_typed_in_dollars_between_crown_accounts(usd_user):
    src = usd_user.get("/accounts").json()["accounts"][0]
    dst = usd_user.post("/accounts", json={"name": "Наличные", "currency": "CZK", "kind": "cash"}).json()
    r = usd_user.post(
        "/transfers",
        json={"from_account_id": src["id"], "to_account_id": dst["id"], "amount": "3", "currency": "USD"},
    )
    assert r.status_code == 201, r.text
    assert Decimal(r.json()["amount_from"]) == Decimal("60.00")
    assert Decimal(r.json()["amount_to"]) == Decimal("60.00")


def test_recurring_payment_typed_in_dollars_is_charged_in_crowns(usd_user):
    r = usd_user.post(
        "/recurring",
        json={"amount": "50", "currency": "USD", "type": "expense", "day_of_month": 28, "description": "Аренда"},
    )
    assert r.status_code == 201, r.text
    assert Decimal(r.json()["amount"]) == Decimal("1000.00")
    r = usd_user.patch(f"/recurring/{r.json()['id']}", json={"amount": "40", "currency": "USD"})
    assert Decimal(r.json()["amount"]) == Decimal("800.00")


def test_a_tiny_amount_that_rounds_to_zero_is_refused(usd_user):
    usd_user.patch("/auth/settings", json={"base_currency": "CZK"})
    acc = usd_user.post("/accounts", json={"name": "Dollars", "currency": "USD"}).json()
    r = usd_user.post(
        "/transactions",
        json={
            "amount": "0.01",
            "currency": "CZK",
            "type": "expense",
            "date": today().isoformat(),
            "account_id": acc["id"],
        },
    )
    assert r.status_code == 422
