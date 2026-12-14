"""Edge cases: odd amounts, dates, names, archived accounts — nothing should crash or slip through."""

from datetime import date

import pytest

from app.core.dates import today as _app_today
from app.services import rates
from tests.helpers import make_cat

DAILY = (
    f"{_app_today():%d %b %Y} #233\nCountry|Currency|Amount|Code|Rate\nEMU|euro|1|EUR|24.400\nUSA|dollar|1|USD|22.589\n"
)
MONTHLY = "30 Nov 2026 #11\nCountry|Currency|Amount|Code|Rate\nKazakhstan|tenge|100|KZT|4.901\n"
TODAY = date.today().isoformat()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(rates, "_download", lambda url: MONTHLY if "fx_rates" in url else DAILY)


@pytest.mark.parametrize("amount", ["0", "-5", "0.001", "abc", "NaN", "Infinity", "12345678901.00", "", None])
def test_bad_amounts_rejected(client, amount):
    r = client.post("/transactions", json={"amount": amount, "type": "expense", "date": TODAY})
    assert r.status_code == 422, (amount, r.status_code, r.text)


def test_biggest_amount_works(client):
    r = client.post("/transactions", json={"amount": "9999999999.99", "type": "income", "date": TODAY})
    assert r.status_code == 201
    assert client.get("/stats/balance").status_code == 200


@pytest.mark.parametrize("day", ["2026-02-30", "2026-13-01", "26-12-01", "сегодня", ""])
def test_bad_dates_rejected(client, day):
    assert client.post("/transactions", json={"amount": "1", "type": "expense", "date": day}).status_code == 422


@pytest.mark.parametrize("day", ["1899-12-31", "2201-01-01"])
def test_absurd_years_rejected(client, day):
    r = client.post("/transactions", json={"amount": "1", "type": "expense", "date": day})
    assert r.status_code == 422, r.text


def test_long_and_unicode_text(client):
    ok = client.post(
        "/transactions",
        json={"amount": "1", "type": "expense", "date": TODAY, "description": "🍕 Пицца «Mamma» — 😀" * 5},
    )
    assert ok.status_code == 201
    long = client.post(
        "/transactions", json={"amount": "1", "type": "expense", "date": TODAY, "description": "x" * 256}
    )
    assert long.status_code == 422


@pytest.mark.parametrize(
    "path, body",
    [
        ("/categories", {"name": "   ", "type": "expense"}),
        ("/categories", {"name": "", "type": "expense"}),
        ("/accounts", {"name": "   "}),
        ("/goals", {"name": "  ", "target_amount": "100"}),
        ("/goals", {"name": "Цель", "target_amount": "0"}),
        ("/accounts", {"name": "Счёт", "currency": "RUB"}),
        ("/accounts", {"name": "Счёт", "kind": "crypto"}),
    ],
)
def test_empty_names_and_bad_choices(client, path, body):
    assert client.post(path, json=body).status_code == 422, (path, body)


def test_category_names_unique_ignoring_case_cyrillic(client):
    assert client.post("/categories", json={"name": "Еда", "type": "expense"}).status_code == 201
    assert client.post("/categories", json={"name": "еда", "type": "expense"}).status_code == 409
    assert client.post("/categories", json={"name": " ЕДА ", "type": "expense"}).status_code == 409
    # the same name as an income category is fine
    assert client.post("/categories", json={"name": "Еда", "type": "income"}).status_code == 201
    other = client.post("/categories", json={"name": "Кафе", "type": "expense"}).json()["id"]
    assert client.patch(f"/categories/{other}", json={"name": "ЕДА"}).status_code == 409


def test_budget_limits(client):
    food = make_cat(client, "Еда", "expense")
    salary = make_cat(client, "Зарплата", "income")
    assert client.put(f"/budgets/{food}", json={"amount": "0"}).status_code == 422
    assert client.put(f"/budgets/{food}", json={"amount": "-10"}).status_code == 422
    assert client.put(f"/budgets/{salary}", json={"amount": "100"}).status_code == 422  # budgets are for expenses


def test_stats_params(client):
    for params in ({"year": 2026, "month": 13}, {"year": 2026, "month": 0}, {"year": 1, "month": 1}):
        assert client.get("/stats/monthly", params=params).status_code == 422, params
    assert client.get("/stats/trend", params={"months": 10000}).status_code == 422
    assert client.get("/transactions", params={"limit": 100000}).status_code == 422
    assert client.get("/transactions", params={"offset": -1}).status_code == 422
    assert client.get("/transactions", params={"date_from": "2026-12-31", "date_to": "2026-01-01"}).status_code == 422


def test_archived_account_gets_no_new_money(client):
    main = client.get("/accounts").json()["accounts"][0]
    old = client.post("/accounts", json={"name": "Старая карта"}).json()
    client.post("/transactions", json={"amount": "5", "type": "expense", "date": TODAY, "account_id": old["id"]})
    assert client.patch(f"/accounts/{old['id']}", json={"archived": True}).status_code == 200
    r = client.post("/transactions", json={"amount": "1", "type": "expense", "date": TODAY, "account_id": old["id"]})
    assert r.status_code == 422 and "archived" in r.json()["detail"].lower()
    r = client.post("/transfers", json={"from_account_id": main["id"], "to_account_id": old["id"], "amount": "1"})
    assert r.status_code == 422
    r = client.post("/recurring", json={"amount": "1", "type": "expense", "day_of_month": 1, "account_id": old["id"]})
    assert r.status_code == 422
    # old operations on it can still be edited
    tx = client.get("/transactions", params={"account_id": old["id"]}).json()["items"][0]
    assert client.patch(f"/transactions/{tx['id']}", json={"amount": "6"}).status_code == 200


def test_deleting_category_keeps_operations(client):
    food = make_cat(client, "Еда", "expense")
    client.post("/transactions", json={"amount": "5", "type": "expense", "date": TODAY, "category_id": food})
    client.put(f"/budgets/{food}", json={"amount": "100"})
    client.post("/recurring", json={"amount": "1", "type": "expense", "day_of_month": 1, "category_id": food})
    assert client.delete(f"/categories/{food}").status_code == 204
    items = client.get("/transactions").json()["items"]
    assert items[0]["category"] is None
    assert client.get("/budgets", params={"year": date.today().year, "month": date.today().month}).json() == []
    assert client.get("/recurring").json()[0]["category"] is None
    assert (
        client.get("/stats/monthly", params={"year": date.today().year, "month": date.today().month}).status_code == 200
    )


def test_wrong_category_type_rejected(client):
    salary = make_cat(client, "Зарплата", "income")
    r = client.post("/transactions", json={"amount": "1", "type": "expense", "date": TODAY, "category_id": salary})
    assert r.status_code == 422
    food = make_cat(client, "Еда", "expense")
    tx = client.post(
        "/transactions", json={"amount": "1", "type": "expense", "date": TODAY, "category_id": food}
    ).json()
    # switching type would leave an expense category on an income
    assert client.patch(f"/transactions/{tx['id']}", json={"type": "income"}).status_code == 422


def test_goal_contribution_precision_and_zero(client):
    g = client.post("/goals", json={"name": "Цель", "target_amount": "100"}).json()
    assert client.post(f"/goals/{g['id']}/contributions", json={"amount": "0"}).status_code == 422
    assert client.post(f"/goals/{g['id']}/contributions", json={"amount": "0.001"}).status_code == 422
    assert client.post(f"/goals/{g['id']}/contributions", json={"amount": "33.33"}).status_code == 201


def test_transfer_amount_limits(client):
    main = client.get("/accounts").json()["accounts"][0]
    other = client.post("/accounts", json={"name": "Наличные", "kind": "cash"}).json()
    for amount in ("0", "-1", "abc"):
        r = client.post(
            "/transfers", json={"from_account_id": main["id"], "to_account_id": other["id"], "amount": amount}
        )
        assert r.status_code == 422, amount


def test_recurring_totals_come_in_main_currency(client):
    """Bug from a real user: monthly totals added crowns and tenge as one number."""
    from decimal import ROUND_HALF_UP, Decimal

    assert client.patch("/auth/settings", json={"base_currency": "KZT"}).status_code == 200
    r = client.post("/recurring", json={"amount": "1000", "type": "expense", "day_of_month": 5})
    assert r.status_code == 201
    rule = client.get("/recurring").json()[0]
    expected = (Decimal("1000") / (Decimal("4.901") / 100)).quantize(Decimal("0.01"), ROUND_HALF_UP)
    assert rule["amount"] == "1000.00"
    assert Decimal(rule["amount_base"]) == expected  # ≈ 20 404 ₸, not 1 000
