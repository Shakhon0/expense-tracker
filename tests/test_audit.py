"""Security audit: one user must never read, change or delete another user's data.

The "owner" creates one of everything; the "attacker" (another logged-in user) and an
anonymous visitor then try every endpoint with the owner's ids. Finally the owner's
data must be exactly as before.
"""

import time
from datetime import date

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.dates import today as _app_today
from app.core.security import SECRET_KEY
from app.main import app
from app.services import rates
from tests.helpers import new_client

DAILY = (
    f"{_app_today():%d %b %Y} #233\nCountry|Currency|Amount|Code|Rate\nEMU|euro|1|EUR|24.400\nUSA|dollar|1|USD|22.589\n"
)
MONTHLY = "30 Nov 2026 #11\nCountry|Currency|Amount|Code|Rate\nKazakhstan|tenge|100|KZT|4.901\n"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(rates, "_download", lambda url: MONTHLY if "fx_rates" in url else DAILY)


def ok(r, code=None):
    assert r.status_code < 300 if code is None else r.status_code == code, (r.status_code, r.text)
    return r.json() if r.content else None


def build_owner(c, secret="секрет"):
    """One of everything."""
    ids = {}
    ids["cat"] = ok(c.post("/categories", json={"name": "Еда", "type": "expense"}))["id"]
    ids["cat_in"] = ok(c.post("/categories", json={"name": "Зарплата", "type": "income"}))["id"]
    accounts = ok(c.get("/accounts"))["accounts"]
    ids["acc"] = accounts[0]["id"]
    ids["acc2"] = ok(c.post("/accounts", json={"name": "Сбережения", "kind": "savings", "initial_balance": "1000"}))[
        "id"
    ]
    ids["tx"] = ok(
        c.post(
            "/transactions",
            json={
                "amount": "100",
                "type": "expense",
                "date": date.today().isoformat(),
                "category_id": ids["cat"],
                "description": secret,
            },
        )
    )["id"]
    ok(c.put(f"/budgets/{ids['cat']}", json={"amount": "500"}))
    ids["rule"] = ok(
        c.post("/recurring", json={"amount": "50", "type": "expense", "day_of_month": 1, "category_id": ids["cat"]})
    )["id"]
    ids["transfer"] = ok(
        c.post("/transfers", json={"from_account_id": ids["acc"], "to_account_id": ids["acc2"], "amount": "10"})
    )["id"]
    goal = ok(c.post("/goals", json={"name": "Ноутбук", "target_amount": "1000", "saved": "100"}))
    ids["goal"] = goal["id"]
    ids["contrib"] = goal["contributions"][0]["id"]
    ids["key"] = ok(c.post("/api-keys", json={"name": "iPhone"}))["id"]
    return ids


def snapshot(c):
    """Everything the owner can see, to compare before/after the attack."""
    return {
        "cats": ok(c.get("/categories")),
        "txs": ok(c.get("/transactions", params={"limit": 200}))["items"],
        "accounts": ok(c.get("/accounts", params={"include_archived": True}))["accounts"],
        "transfers": ok(c.get("/transfers")),
        "budgets": ok(c.get("/budgets", params={"year": date.today().year, "month": date.today().month})),
        "rules": ok(c.get("/recurring")),
        "goals": ok(c.get("/goals", params={"include_archived": True})),
        "keys": ok(c.get("/api-keys")),
        "me": ok(c.get("/auth/me")),
    }


def attacks(i, mine):
    """(method, path, json) — each must be refused (404/422/409), never succeed."""
    today = date.today().isoformat()
    return [
        ("GET", f"/categories/{i['cat']}", None),
        ("PATCH", f"/categories/{i['cat']}", {"name": "взломано"}),
        ("DELETE", f"/categories/{i['cat']}", None),
        ("GET", f"/transactions/{i['tx']}", None),
        ("PATCH", f"/transactions/{i['tx']}", {"amount": "1"}),
        ("DELETE", f"/transactions/{i['tx']}", None),
        ("PUT", f"/budgets/{i['cat']}", {"amount": "1"}),
        ("DELETE", f"/budgets/{i['cat']}", None),
        ("PATCH", f"/recurring/{i['rule']}", {"amount": "1"}),
        ("DELETE", f"/recurring/{i['rule']}", None),
        ("PATCH", f"/accounts/{i['acc']}", {"name": "взломано"}),
        ("PATCH", f"/accounts/{i['acc2']}", {"archived": True}),
        ("DELETE", f"/accounts/{i['acc2']}", None),
        ("DELETE", f"/transfers/{i['transfer']}", None),
        ("PATCH", f"/goals/{i['goal']}", {"name": "взломано"}),
        ("DELETE", f"/goals/{i['goal']}", None),
        ("POST", f"/goals/{i['goal']}/contributions", {"amount": "-100"}),
        ("DELETE", f"/goals/{i['goal']}/contributions/{i['contrib']}", None),
        ("DELETE", f"/goals/{mine['goal']}/contributions/{i['contrib']}", None),
        ("DELETE", f"/api-keys/{i['key']}", None),
        # using the owner's objects inside the attacker's own records
        ("POST", "/transactions", {"amount": "1", "type": "expense", "date": today, "category_id": i["cat"]}),
        ("POST", "/transactions", {"amount": "1", "type": "expense", "date": today, "account_id": i["acc"]}),
        ("PATCH", f"/transactions/{mine['tx']}", {"category_id": i["cat"]}),
        ("PATCH", f"/transactions/{mine['tx']}", {"account_id": i["acc"]}),
        ("POST", "/recurring", {"amount": "1", "type": "expense", "day_of_month": 1, "category_id": i["cat"]}),
        ("POST", "/recurring", {"amount": "1", "type": "expense", "day_of_month": 1, "account_id": i["acc"]}),
        ("PATCH", f"/recurring/{mine['rule']}", {"account_id": i["acc"]}),
        ("PATCH", f"/recurring/{mine['rule']}", {"category_id": i["cat"]}),
        # moving money out of / into someone else's account
        ("POST", "/transfers", {"from_account_id": i["acc2"], "to_account_id": mine["acc"], "amount": "999"}),
        ("POST", "/transfers", {"from_account_id": mine["acc"], "to_account_id": i["acc2"], "amount": "1"}),
        ("POST", "/transfers", {"from_account_id": i["acc"], "to_account_id": i["acc2"], "amount": "1"}),
    ]


def test_other_user_cannot_touch_anything(client):
    owner = client
    i = build_owner(owner)
    before = snapshot(owner)

    attacker = new_client("attacker@example.com")
    mine = build_owner(attacker, secret="моё")
    for method, path, body in attacks(i, mine):
        r = attacker.request(method, path, json=body)
        assert r.status_code in (403, 404, 409, 422), f"{method} {path} {body} → {r.status_code} {r.text}"

    # filters with someone else's ids show nothing of theirs
    for params in ({"category_id": i["cat"]}, {"account_id": i["acc"]}):
        assert attacker.get("/transactions", params=params).json()["total"] == 0
        assert (
            b"\xd1\x81\xd0\xb5\xd0\xba\xd1\x80\xd0\xb5\xd1\x82"
            not in attacker.get("/export/transactions.csv", params=params).content
        )
    assert attacker.get("/transfers", params={"account_id": i["acc"]}).json() == []
    # searches / suggestions never leak another user's descriptions
    assert "секрет" not in attacker.get("/transactions/descriptions", params={"q": "се"}).text
    assert "секрет" not in attacker.get("/transactions", params={"q": "секрет"}).text
    assert "секрет" not in attacker.get("/transactions/suggestions").text

    assert snapshot(owner) == before


def test_anonymous_gets_nothing(client):
    i = build_owner(client)
    anon = TestClient(app)
    public = {
        "/health",
        "/auth/config",
        "/auth/register",
        "/auth/demo",  # opens an account with made-up data, never a real one
        "/auth/login",
        "/auth/forgot-password",
        "/auth/reset-password",
        "/hooks/payment",
    }
    for route in app.openapi()["paths"].items():
        path, methods = route
        if path in public:
            continue
        concrete = (
            path.replace("{category_id}", str(i["cat"]))
            .replace("{tx_id}", str(i["tx"]))
            .replace("{rule_id}", str(i["rule"]))
            .replace("{account_id}", str(i["acc"]))
            .replace("{transfer_id}", str(i["transfer"]))
            .replace("{goal_id}", str(i["goal"]))
            .replace("{contribution_id}", str(i["contrib"]))
            .replace("{key_id}", str(i["key"]))
        )
        for method in methods:
            r = anon.request(method.upper(), concrete, json={})
            assert r.status_code == 401, f"{method.upper()} {concrete} → {r.status_code}"
    # the payment hook needs a personal key
    assert anon.post("/hooks/payment", json={"amount": "1"}).status_code == 401


def _client_with(token):
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {token}"
    return c


def test_forged_and_old_tokens_are_rejected(client):
    me = client.get("/auth/me").json()["id"]
    now = int(time.time())
    forged = [
        jwt.encode({"sub": str(me), "iat": now, "exp": now + 3600}, "wrong-secret", algorithm="HS256"),
        jwt.encode({"sub": str(me), "iat": now - 7200, "exp": now - 3600}, SECRET_KEY, algorithm="HS256"),  # expired
        jwt.encode({"sub": str(me), "iat": now, "exp": now + 3600}, None, algorithm="none"),  # alg=none
        jwt.encode({"sub": "999999", "iat": now, "exp": now + 3600}, SECRET_KEY, algorithm="HS256"),  # no such user
        jwt.encode({"sub": "abc", "iat": now, "exp": now + 3600}, SECRET_KEY, algorithm="HS256"),
        jwt.encode({"iat": now, "exp": now + 3600}, SECRET_KEY, algorithm="HS256"),  # no subject
        "not-a-token",
        "",
    ]
    for token in forged:
        assert _client_with(token).get("/transactions").status_code == 401, token
    # a personal Apple Pay key is not a login
    key = client.post("/api-keys", json={"name": "x"}).json()["key"]
    assert _client_with(key).get("/transactions").status_code == 401


def test_registration_and_login_inputs(client):
    anon = TestClient(app)
    # the same email in another case / with spaces is the same account
    assert anon.post("/auth/register", json={"email": "  ME@Example.com ", "password": "secret123"}).status_code == 409
    assert anon.post("/auth/login", json={"email": "ME@EXAMPLE.COM", "password": "secret123"}).status_code == 200
    for bad in (
        {"email": "not-an-email", "password": "secret123"},
        {"email": "a@b.c", "password": "short"},
        {"email": "x@example.com", "password": "x" * 200},
        {"email": "x" * 300 + "@example.com", "password": "secret123"},
    ):
        assert anon.post("/auth/register", json=bad).status_code == 422, bad
    # the error doesn't reveal whether the email exists
    a = anon.post("/auth/login", json={"email": "nobody@example.com", "password": "secret123"}).json()
    b = anon.post("/auth/login", json={"email": "me@example.com", "password": "wrongpass1"}).json()
    assert a == b


def test_export_never_contains_live_formulas(client):
    import io

    from openpyxl import load_workbook

    evil = '=HYPERLINK("http://evil.example","click")'
    cat = client.post("/categories", json={"name": "+cmd|calc", "type": "expense"}).json()["id"]
    client.post(
        "/transactions",
        json={
            "amount": "1",
            "type": "expense",
            "date": date.today().isoformat(),
            "description": evil,
            "category_id": cat,
        },
    )
    wb = load_workbook(io.BytesIO(client.get("/export/transactions.xlsx").content))
    ws = wb["Операции"]
    assert ws["G2"].value == evil and ws["G2"].data_type == "s"
    assert ws["F2"].data_type == "s"
    assert wb["Итоги"]["A2"].data_type == "s"
    csv_line = client.get("/export/transactions.csv").content.decode("utf-8-sig").splitlines()[1]
    assert "'=HYPERLINK" in csv_line and "'+cmd|calc" in csv_line


def test_security_headers(client):
    r = client.get("/")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert "Referrer-Policy" in r.headers


def test_spoofed_forwarded_for_does_not_bypass_rate_limit():
    client = TestClient(app)
    """A visitor who invents a new X-Forwarded-For each time still hits the register limit."""
    codes = []
    for i in range(14):
        r = client.post(
            "/auth/register",
            json={"email": f"spoof{i}@example.com", "password": "password123"},
            # the visitor invents the left part; Render's proxy appends the real address
            headers={"X-Forwarded-For": f"10.0.0.{i}, 198.51.100.9"},
        )
        codes.append(r.status_code)
    assert 429 in codes


def test_cloudflare_header_identifies_visitor():
    from starlette.requests import Request

    from app.core.ratelimit import client_ip

    def req(headers):
        return Request(
            {
                "type": "http",
                "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
                "client": ("1.1.1.1", 1),
            }
        )

    assert client_ip(req({"true-client-ip": "5.5.5.5", "x-forwarded-for": "6.6.6.6, 7.7.7.7"})) == "5.5.5.5"
    assert client_ip(req({"x-forwarded-for": "fake, 7.7.7.7"})) == "7.7.7.7"
    assert client_ip(req({})) == "1.1.1.1"


def test_csp_on_pages_not_on_api(client):
    from app.main import CSP, SWAGGER

    page = TestClient(app).get("/")
    assert page.headers["content-security-policy"] == CSP
    assert "'unsafe-inline'" not in CSP.split("script-src")[1].split(";")[0]
    docs = TestClient(app).get("/docs")  # scripts only from here and one pinned, hash-checked CDN package
    scripts = docs.headers["content-security-policy"].split("script-src")[1].split(";")[0]
    assert scripts.split() == ["'self'", f"{SWAGGER}/"]
    assert docs.text.count(SWAGGER) == docs.text.count('integrity="sha384-') == 2
    assert "content-security-policy" not in TestClient(app).get("/health").headers


def test_shortcut_link_only_from_icloud(monkeypatch):
    c = TestClient(app)
    monkeypatch.delenv("SHORTCUT_URL", raising=False)
    assert c.get("/auth/config").json()["shortcut_url"] is None
    monkeypatch.setenv("SHORTCUT_URL", "https://evil.example/x")
    assert c.get("/auth/config").json()["shortcut_url"] is None
    monkeypatch.setenv("SHORTCUT_URL", "https://www.icloud.com/shortcuts/abc123")
    assert c.get("/auth/config").json()["shortcut_url"] == "https://www.icloud.com/shortcuts/abc123"
