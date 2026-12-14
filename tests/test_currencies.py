"""The 12 new currencies: daily ones (PLN, GBP …) and monthly ones (UAH, UZS …) convert like the old four."""

from decimal import Decimal

import pytest

from app.core.dates import today
from app.services import rates

DAILY = (
    f"{today():%d %b %Y} #238\nCountry|Currency|Amount|Code|Rate\n"
    "EMU|euro|1|EUR|24.495\nPoland|zloty|1|PLN|5.483\nUnited Kingdom|pound|1|GBP|29.336\n"
    "Japan|yen|100|JPY|14.048\nTurkey|lira|100|TRY|44.226\nUSA|dollar|1|USD|22.647\n"
)
MONTHLY = (
    "30 Nov 2026 #11\nCountry|Currency|Amount|Code|Rate\n"
    "Kazakhstan|tenge|100|KZT|4.901\nUkraine|hryvna|100|UAH|49.758\nUzbekistan|sum|1000|UZS|1.865\n"
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(rates, "_download", lambda url: MONTHLY if "fx_rates" in url else DAILY)


def test_new_currencies_convert(client):
    pln = client.post("/accounts", json={"name": "Złotówki", "currency": "PLN"}).json()
    uah = client.post("/accounts", json={"name": "Гривны", "currency": "UAH"}).json()
    day = today().isoformat()
    assert (
        client.post(
            "/transactions", json={"amount": "100", "type": "expense", "date": day, "account_id": pln["id"]}
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/transactions", json={"amount": "1000", "type": "expense", "date": day, "account_id": uah["id"]}
        ).status_code
        == 201
    )
    items = client.get("/transactions").json()
    items = items if isinstance(items, list) else items["items"]
    base = sorted(Decimal(t["amount_base"]) for t in items)
    assert base == [Decimal("497.58"), Decimal("548.30")]  # 1000 UAH × 0.49758; 100 PLN × 5.483 (in CZK)


def test_main_currency_can_be_pound(client):
    r = client.patch("/auth/settings", json={"base_currency": "GBP"})
    assert r.status_code == 200 and r.json()["base_currency"] == "GBP"
    client.post("/transactions", json={"amount": "293.36", "type": "income", "date": today().isoformat()})
    items = client.get("/transactions").json()
    items = items if isinstance(items, list) else items["items"]
    assert Decimal(items[0]["amount_base"]) == Decimal("10.00")  # 293.36 Kč at 29.336 Kč/£


def test_unknown_currency_is_refused(client):
    assert client.post("/accounts", json={"name": "Рубли", "currency": "RUB"}).status_code == 422
    assert client.patch("/auth/settings", json={"base_currency": "XYZ"}).status_code == 422


def test_rates_list_has_all_currencies(client):
    got = client.get("/rates").json()["rates"]
    for code in ("PLN", "GBP", "JPY", "TRY", "UAH", "UZS"):
        assert code in got, code
    assert Decimal(got["JPY"]) == Decimal("0.14048")


def test_budget_limits_follow_the_main_currency(client):
    """Bug from a real user: limits typed in tenge stayed the same number after switching to euro."""
    from tests.helpers import make_cat

    assert client.patch("/auth/settings", json={"base_currency": "KZT"}).status_code == 200
    food, home, transport = (make_cat(client, n, "expense") for n in ("Еда", "Жильё", "Транспорт"))
    for cat, limit in ((food, "100000"), (home, "200000"), (transport, "12000")):
        assert client.put(f"/budgets/{cat}", json={"amount": limit}).status_code == 200
    y, m = today().year, today().month

    def limits():
        return {b["category_name"]: b for b in client.get(f"/budgets?year={y}&month={m}").json()}

    assert Decimal(limits()["Жильё"]["limit"]) == Decimal("200000")

    assert client.patch("/auth/settings", json={"base_currency": "EUR"}).status_code == 200
    home_eur = limits()["Жильё"]
    # 200 000 ₸ × 0.04901 Kč/₸ ÷ 24.495 Kč/€ ≈ 400.16 €
    assert Decimal(home_eur["limit"]) == Decimal("400.16")
    assert Decimal(home_eur["limit_original"]) == Decimal("200000") and home_eur["limit_currency"] == "KZT"

    # back to tenge: exactly the number that was typed, no rounding drift
    client.patch("/auth/settings", json={"base_currency": "CZK"})
    client.patch("/auth/settings", json={"base_currency": "KZT"})
    assert {k: Decimal(v["limit"]) for k, v in limits().items()} == {
        "Еда": Decimal("100000"),
        "Жильё": Decimal("200000"),
        "Транспорт": Decimal("12000"),
    }


def test_new_limit_is_kept_in_the_current_main_currency(client):
    from tests.helpers import make_cat

    client.patch("/auth/settings", json={"base_currency": "EUR"})
    cat = make_cat(client, "Кафе", "expense")
    client.put(f"/budgets/{cat}", json={"amount": "300"})
    client.patch("/auth/settings", json={"base_currency": "CZK"})
    b = client.get(f"/budgets?year={today().year}&month={today().month}").json()[0]
    assert b["limit_currency"] == "EUR" and Decimal(b["limit_original"]) == Decimal("300")
    assert Decimal(b["limit"]) == Decimal("7348.50")  # 300 € × 24.495
