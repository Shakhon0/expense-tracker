from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.dates import today as _app_today
from app.routers.automation import parse_money
from app.routers.goals import months_between
from app.services import rates
from tests.helpers import make_cat, new_client

DAILY = f"""{_app_today():%d %b %Y} #233
Country|Currency|Amount|Code|Rate
EMU|euro|1|EUR|24.400
USA|dollar|1|USD|22.589
Japan|yen|100|JPY|14.026
"""
MONTHLY = """"30 Nov 2026 #11"
"Country|Currency|Amount|Code|Rate"
"Kazakhstan|tenge|100|KZT|4.901"
"""


@pytest.fixture(autouse=True)
def cnb(monkeypatch):
    """No network in tests: ČNB answers with fixed files. Returns the list of requested URLs."""
    calls = []

    def fake_download(url):
        calls.append(url)
        if "fx_rates" in url:
            return MONTHLY
        return DAILY

    monkeypatch.setattr(rates, "_download", fake_download)
    return calls


def account(client, **kw):
    r = client.post("/accounts", json=kw)
    assert r.status_code == 201, r.text
    return r.json()


def accounts(client):
    return {a["name"]: a for a in client.get("/accounts").json()["accounts"]}


# ---------------------------------------------------------------- rates


def test_parse_cnb_files():
    declared, daily = rates.parse(DAILY)
    assert declared == _app_today()  # the fake ČNB answer is always dated today
    assert daily["EUR"] == Decimal("24.400") and daily["JPY"] == Decimal("0.14026")
    declared, monthly = rates.parse(MONTHLY)
    assert declared == date(2026, 11, 30) and monthly["KZT"] == Decimal("0.04901")


def test_rates_are_cached(client, cnb):
    r = client.get("/rates").json()["rates"]
    assert Decimal(r["CZK"]) == 1 and Decimal(r["EUR"]) == Decimal("24.4") and Decimal(r["KZT"]) == Decimal("0.04901")
    n = len(cnb)
    client.get("/rates")
    assert len(cnb) == n  # second time from the database


def test_rates_survive_cnb_outage(client, monkeypatch):
    client.get("/rates")  # cache today's rates

    def broken(url):
        raise OSError("network down")

    monkeypatch.setattr(rates, "_download", broken)
    later = (date.today() + timedelta(days=0)).isoformat()
    assert Decimal(client.get("/rates", params={"on": later}).json()["rates"]["EUR"]) == Decimal("24.4")


# ---------------------------------------------------------------- accounts


def test_default_account_and_old_operations(client):
    client.post("/transactions", json={"amount": "100", "type": "expense", "date": "2026-12-01"})
    accs = client.get("/accounts").json()
    assert [a["name"] for a in accs["accounts"]] == ["Основной"]
    assert Decimal(accs["accounts"][0]["balance"]) == Decimal("-100")
    tx = client.get("/transactions").json()["items"][0]
    assert tx["account"]["name"] == "Основной" and tx["account"]["currency"] == "CZK"
    assert Decimal(tx["amount_base"]) == Decimal("100")


def test_accounts_balances_and_total(client):
    cash = account(client, name="Наличные", kind="cash", initial_balance="500")
    eur = account(client, name="Revolut EUR", currency="EUR", initial_balance="100")
    client.post(
        "/transactions",
        json={"amount": "20", "type": "expense", "date": date.today().isoformat(), "account_id": eur["id"]},
    )
    client.post(
        "/transactions",
        json={"amount": "150", "type": "expense", "date": date.today().isoformat(), "account_id": cash["id"]},
    )
    a = accounts(client)
    assert Decimal(a["Revolut EUR"]["balance"]) == Decimal("80.00")
    assert Decimal(a["Revolut EUR"]["balance_base"]) == Decimal("1952.00")  # 80 × 24.40
    assert Decimal(a["Наличные"]["balance"]) == Decimal("350.00")
    total = Decimal(client.get("/accounts").json()["total_base"])
    assert total == Decimal("2302.00")  # Основной 0 + 350 + 1952


def test_foreign_currency_counts_in_czk_everywhere(client):
    eur = account(client, name="EUR", currency="EUR")
    food = make_cat(client, "Еда", "expense")
    day = date.today()
    client.post(
        "/transactions",
        json={"amount": "10", "type": "expense", "date": day.isoformat(), "account_id": eur["id"], "category_id": food},
    )
    client.post("/transactions", json={"amount": "56", "type": "expense", "date": day.isoformat(), "category_id": food})
    stats = client.get("/stats/monthly", params={"year": day.year, "month": day.month}).json()
    assert Decimal(stats["expense"]) == Decimal("300.00")  # 10 € = 244 Kč + 56 Kč
    client.put(f"/budgets/{food}", json={"amount": "250"})
    b = client.get("/budgets", params={"year": day.year, "month": day.month}).json()[0]
    assert Decimal(b["spent"]) == Decimal("300.00") and b["status"] == "over"
    tx = client.get("/transactions", params={"account_id": eur["id"]}).json()
    assert tx["total"] == 1 and tx["items"][0]["amount"] == "10.00" and tx["items"][0]["amount_base"] == "244.00"


def test_changing_amount_or_account_recomputes_czk(client):
    eur = account(client, name="EUR", currency="EUR")
    tx = client.post(
        "/transactions", json={"amount": "100", "type": "expense", "date": date.today().isoformat()}
    ).json()
    tx = client.patch(f"/transactions/{tx['id']}", json={"account_id": eur["id"]}).json()
    assert tx["amount_base"] == "2440.00"
    tx = client.patch(f"/transactions/{tx['id']}", json={"amount": "1"}).json()
    assert tx["amount_base"] == "24.40"


def test_account_rules(client):
    main = accounts(client)["Основной"]
    assert client.post("/accounts", json={"name": "основной"}).status_code == 409
    assert client.patch(f"/accounts/{main['id']}", json={"archived": True}).status_code == 409  # last active one
    client.post("/transactions", json={"amount": "1", "type": "expense", "date": "2026-12-01"})
    assert client.patch(f"/accounts/{main['id']}", json={"currency": "EUR"}).status_code == 409
    assert client.delete(f"/accounts/{main['id']}").status_code == 409
    empty = account(client, name="Пустой")
    assert client.delete(f"/accounts/{empty['id']}").status_code == 204
    other = account(client, name="Карта")
    assert client.patch(f"/accounts/{main['id']}", json={"archived": True}).status_code == 200
    assert list(accounts(client)) == ["Карта"]
    # new operations without an account now go to the first active one
    tx = client.post("/transactions", json={"amount": "5", "type": "income", "date": "2026-12-02"}).json()
    assert tx["account"]["id"] == other["id"]


def test_accounts_are_private(client):
    stranger = new_client("x@example.com")
    acc = account(client, name="Моя карта")
    assert stranger.patch(f"/accounts/{acc['id']}", json={"name": "ха"}).status_code == 404
    r = stranger.post(
        "/transactions", json={"amount": "1", "type": "expense", "date": "2026-12-01", "account_id": acc["id"]}
    )
    assert r.status_code == 422
    assert "Моя карта" not in accounts(stranger)


# ---------------------------------------------------------------- transfers


def test_transfer_same_currency_is_not_income_or_expense(client):
    main = accounts(client)["Основной"]
    savings = account(client, name="Сбережения", kind="savings")
    client.post("/transactions", json={"amount": "1000", "type": "income", "date": date.today().isoformat()})
    r = client.post("/transfers", json={"from_account_id": main["id"], "to_account_id": savings["id"], "amount": "300"})
    assert r.status_code == 201 and r.json()["amount_to"] == "300.00"
    a = accounts(client)
    assert a["Основной"]["balance"] == "700.00" and a["Сбережения"]["balance"] == "300.00"
    day = date.today()
    stats = client.get("/stats/monthly", params={"year": day.year, "month": day.month}).json()
    assert stats["income"] == "1000.00" and stats["expense"] == "0.00"
    assert client.delete(f"/transfers/{r.json()['id']}").status_code == 204
    assert accounts(client)["Сбережения"]["balance"] == "0.00"


def test_transfer_between_currencies(client):
    main = accounts(client)["Основной"]
    eur = account(client, name="EUR", currency="EUR")
    auto = client.post(
        "/transfers", json={"from_account_id": main["id"], "to_account_id": eur["id"], "amount": "244"}
    ).json()
    assert auto["amount_to"] == "10.00"  # by ČNB rate
    manual = client.post(
        "/transfers",
        json={"from_account_id": eur["id"], "to_account_id": main["id"], "amount": "5", "amount_to": "120"},
    ).json()
    assert manual["amount_to"] == "120.00"  # what the bank actually gave
    a = accounts(client)
    assert a["EUR"]["balance"] == "5.00" and a["Основной"]["balance"] == "-124.00"
    assert len(client.get("/transfers", params={"account_id": eur["id"]}).json()) == 2
    same = client.post("/transfers", json={"from_account_id": eur["id"], "to_account_id": eur["id"], "amount": "1"})
    assert same.status_code == 422


# ---------------------------------------------------------------- goals


def test_months_between():
    assert months_between(date(2026, 12, 7), date(2027, 5, 31)) == 6
    assert months_between(date(2026, 12, 7), date(2027, 5, 1)) == 5
    assert months_between(date(2026, 12, 7), date(2026, 12, 20)) == 1
    assert months_between(date(2026, 12, 7), date(2026, 12, 1)) == 0


def test_goal_progress_and_monthly_plan(client):
    target = date.today().replace(day=1) + timedelta(days=200)
    g = client.post(
        "/goals", json={"name": "Ноутбук", "target_amount": "30000", "target_date": target.isoformat(), "saved": "6000"}
    ).json()
    assert g["saved"] == "6000.00" and g["remaining"] == "24000.00" and g["percent"] == 20.0
    assert g["months_left"] >= 6 and Decimal(g["monthly_needed"]) * g["months_left"] >= Decimal("24000")
    g = client.post(f"/goals/{g['id']}/contributions", json={"amount": "24000", "note": "Премия"}).json()
    assert g["reached"] and g["remaining"] == "0.00" and g["monthly_needed"] == "0"
    too_much = client.post(f"/goals/{g['id']}/contributions", json={"amount": "-40000"})
    assert too_much.status_code == 422
    g = client.post(f"/goals/{g['id']}/contributions", json={"amount": "-1000"}).json()
    assert g["saved"] == "29000.00" and not g["reached"]
    last = g["contributions"][0]["id"]
    g = client.delete(f"/goals/{g['id']}/contributions/{last}").json()
    assert g["saved"] == "30000.00"
    assert client.patch(f"/goals/{g['id']}", json={"archived": True}).status_code == 200
    assert client.get("/goals").json() == []
    assert len(client.get("/goals", params={"include_archived": True}).json()) == 1


def test_goal_without_date_and_privacy(client):
    g = client.post("/goals", json={"name": "Подушка", "target_amount": "100000", "currency": "EUR"}).json()
    assert g["months_left"] is None and g["monthly_needed"] is None and g["currency"] == "EUR"
    stranger = new_client("y@example.com")
    assert stranger.post(f"/goals/{g['id']}/contributions", json={"amount": "1"}).status_code == 404
    assert stranger.delete(f"/goals/{g['id']}").status_code == 404


# ---------------------------------------------------------------- Apple Pay / Android


@pytest.mark.parametrize(
    "text, amount, currency",
    [
        ("149,90 Kč", "149.90", "CZK"),
        ("1 234,50 Kč", "1234.50", "CZK"),
        ("1 234,50 Kč", "1234.50", "CZK"),
        ("€12.50", "12.50", "EUR"),
        ("$1,234.56", "1234.56", "USD"),
        ("US$5", "5.00", "USD"),
        ("2 500 ₸", "2500.00", "KZT"),
        ("Platba kartou 89,00 CZK, Albert", "89.00", "CZK"),
        ("1,234 Kč", "1234.00", "CZK"),
        ("99", "99.00", None),
    ],
)
def test_parse_money(text, amount, currency):
    assert parse_money(text) == (Decimal(amount), currency)
    assert parse_money(12.5) == (Decimal("12.50"), None)


def test_parse_money_rejects_nonsense():
    for bad in ("Kč", "0,00 Kč", "abc"):
        with pytest.raises(ValueError):
            parse_money(bad)


def make_key(client):
    r = client.post("/api-keys", json={"name": "iPhone"})
    assert r.status_code == 201
    return r.json()["key"]


def test_api_keys(client):
    key = make_key(client)
    listed = client.get("/api-keys").json()
    assert len(listed) == 1 and listed[0]["prefix"] == key[:10] and "key" not in listed[0]
    hook = new_client("z@example.com")  # any client; auth is the key
    hook.headers.pop("Authorization")
    assert hook.post("/hooks/payment", json={"amount": "1 Kč"}).status_code == 401
    assert (
        hook.post("/hooks/payment", json={"amount": "1 Kč"}, headers={"Authorization": "Bearer md_wrong"}).status_code
        == 401
    )
    ok = hook.post("/hooks/payment", json={"amount": "1 Kč"}, headers={"X-Api-Key": key})
    assert ok.status_code == 200
    assert client.get("/api-keys").json()[0]["last_used_at"] is not None
    client.delete(f"/api-keys/{listed[0]['id']}")
    assert hook.post("/hooks/payment", json={"amount": "1 Kč"}, headers={"X-Api-Key": key}).status_code == 401
    # a personal key is not a login token
    assert hook.get("/transactions", headers={"Authorization": f"Bearer {key}"}).status_code == 401


def test_apple_pay_payment(client):
    key = make_key(client)
    auth = {"Authorization": f"Bearer {key}"}
    card = account(client, name="Карта Fio", wallet_card="Fio Visa")
    food = make_cat(client, "Еда", "expense")
    # a previous purchase at the same shop decides the category
    client.post(
        "/transactions",
        json={"amount": "50", "type": "expense", "date": "2026-11-01", "description": "Albert", "category_id": food},
    )

    r = client.post(
        "/hooks/payment", headers=auth, json={"amount": "149,90 Kč", "merchant": "Albert", "card": "Fio Visa •••• 1234"}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "created"
    tx = body["transaction"]
    assert tx["amount"] == "149.90" and tx["description"] == "Albert" and tx["type"] == "expense"
    assert tx["account"]["id"] == card["id"] and tx["category"]["id"] == food and tx["source"] == "apple_pay"

    again = client.post(
        "/hooks/payment", headers=auth, json={"amount": "149,90 Kč", "merchant": "Albert", "card": "Fio Visa •••• 1234"}
    ).json()
    assert again["status"] == "duplicate" and again["transaction"]["id"] == tx["id"]

    unknown_card = client.post(
        "/hooks/payment", headers=auth, json={"amount": "10 Kč", "merchant": "Kiosk", "card": "Some Mastercard"}
    ).json()
    assert unknown_card["transaction"]["account"]["name"] == "Основной"
    assert unknown_card["transaction"]["category"] is None


def test_payment_abroad_is_converted_to_card_currency(client):
    key = make_key(client)
    r = client.post(
        "/hooks/payment", headers={"X-Api-Key": key}, json={"amount": "€10.00", "merchant": "Lidl Wien"}
    ).json()
    tx = r["transaction"]
    assert tx["account"]["currency"] == "CZK" and tx["amount"] == "244.00"
    assert tx["description"] == "Lidl Wien (10.00 €)"


def test_android_notification_text(client):
    key = make_key(client)
    r = client.post(
        "/hooks/payment",
        headers={"X-Api-Key": key},
        json={"text": "Platba kartou 89,00 CZK u BILLA. Zůstatek 1 000 CZK"},
    )
    tx = r.json()["transaction"]
    assert tx["amount"] == "89.00" and tx["source"] == "android" and tx["description"].startswith("Platba kartou")
    assert client.post("/hooks/payment", headers={"X-Api-Key": key}, json={"merchant": "X"}).status_code == 422
    assert client.post("/hooks/payment", headers={"X-Api-Key": key}, json={"amount": "Kč"}).status_code == 422


# ---------------------------------------------------------------- main currency


def test_main_currency_tenge(client):
    """A user from Kazakhstan: totals, budgets and balances in tenge."""
    assert client.get("/auth/me").json()["base_currency"] == "CZK"
    food = make_cat(client, "Еда", "expense")
    day = date.today()
    # 100 Kč before switching
    client.post(
        "/transactions", json={"amount": "100", "type": "expense", "date": day.isoformat(), "category_id": food}
    )

    r = client.patch("/auth/settings", json={"base_currency": "KZT"})
    assert r.status_code == 200 and r.json()["base_currency"] == "KZT" and r.json()["not_converted"] == 0
    # 100 Kč / 0.04901 Kč per ₸ = 2040.40 ₸
    tx = client.get("/transactions").json()["items"][0]
    assert tx["amount"] == "100.00" and tx["amount_base"] == "2040.40"

    kzt = account(client, name="Kaspi", currency="KZT", initial_balance="50000")
    client.post(
        "/transactions",
        json={
            "amount": "3000",
            "type": "expense",
            "date": day.isoformat(),
            "account_id": kzt["id"],
            "category_id": food,
        },
    )
    stats = client.get("/stats/monthly", params={"year": day.year, "month": day.month}).json()
    assert Decimal(stats["expense"]) == Decimal("5040.40")
    client.put(f"/budgets/{food}", json={"amount": "5000"})
    b = client.get("/budgets", params={"year": day.year, "month": day.month}).json()[0]
    assert Decimal(b["spent"]) == Decimal("5040.40") and b["status"] == "over"

    overview = client.get("/accounts").json()
    assert overview["base_currency"] == "KZT"
    a = {x["name"]: x for x in overview["accounts"]}
    assert a["Kaspi"]["balance"] == "47000.00" and a["Kaspi"]["balance_base"] == "47000.00"
    assert a["Основной"]["balance_base"] == "-2040.40"
    assert Decimal(overview["total_base"]) == Decimal("44959.60")

    # EUR account: € → ₸ through CZK (24.40 / 0.04901)
    eur = account(client, name="EUR", currency="EUR")
    t = client.post(
        "/transactions", json={"amount": "1", "type": "expense", "date": day.isoformat(), "account_id": eur["id"]}
    ).json()
    assert t["amount_base"] == "497.86"

    # back to crowns: everything recounted
    client.patch("/auth/settings", json={"base_currency": "CZK"})
    bases = sorted(i["amount_base"] for i in client.get("/transactions").json()["items"])
    assert bases == ["100.00", "147.03", "24.40"]
    assert client.patch("/auth/settings", json={"base_currency": "RUB"}).status_code == 422


def test_main_currency_export(client):
    client.patch("/auth/settings", json={"base_currency": "KZT"})
    client.post("/transactions", json={"amount": "100", "type": "expense", "date": date.today().isoformat()})
    rows = client.get("/export/transactions.csv").content.decode("utf-8-sig").splitlines()
    assert rows[1].endswith(",2040.40,KZT")
