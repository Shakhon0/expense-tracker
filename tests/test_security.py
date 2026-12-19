from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.ratelimit import limiter
from app.main import app
from app.models import (
    Account,
    ApiKey,
    Budget,
    BudgetAlert,
    Category,
    GoalContribution,
    PushSubscription,
    RecurringRule,
    RecurringRun,
    SavingsGoal,
    Transaction,
    Transfer,
    User,
)
from tests.helpers import TestingSession, new_client

PASSWORD = "secret123"


def _fill(c):
    food = c.post("/categories", json={"name": "Еда", "type": "expense"}).json()["id"]
    c.post("/transactions", json={"amount": "10", "type": "expense", "date": "2026-12-01", "category_id": food})
    cash = c.post("/accounts", json={"name": "Наличные", "kind": "cash"}).json()
    main = [a for a in c.get("/accounts").json()["accounts"] if a["name"] == "Основной"][0]
    c.post("/transfers", json={"from_account_id": main["id"], "to_account_id": cash["id"], "amount": "5"})
    c.put(f"/budgets/{food}", json={"amount": "100"})
    c.post("/recurring", json={"amount": "50", "type": "expense", "day_of_month": 1, "start_date": "2026-11-01"})
    c.post("/recurring/apply")
    g = c.post("/goals", json={"name": "Цель", "target_amount": "100", "saved": "10"}).json()
    c.post(f"/goals/{g['id']}/contributions", json={"amount": "5"})
    c.post("/api-keys", json={"name": "iPhone"})
    # a phone that turned notifications on, and an alert already sent for the budget
    uid = c.get("/auth/me").json()["id"]
    with TestingSession() as db:
        budget_id = db.scalar(select(Budget.id).where(Budget.user_id == uid))
        db.add(
            PushSubscription(user_id=uid, endpoint=f"https://web.push.apple.com/{uid}", p256dh="p" * 87, auth="a" * 22)
        )
        db.add(BudgetAlert(budget_id=budget_id, period="2026-12", level=80))
        db.commit()


def _count(model, user_id=None):
    with TestingSession() as db:
        stmt = select(func.count()).select_from(model)
        if user_id is not None:
            stmt = stmt.where(model.user_id == user_id)
        return db.scalar(stmt)


def test_delete_account_removes_everything(client):
    other = new_client("other@example.com")
    _fill(client)
    _fill(other)
    me = client.get("/auth/me").json()["id"]
    other_runs = _count(RecurringRun) // 2
    assert _count(Transaction, me) > 0 and _count(RecurringRun) > 0 and _count(GoalContribution) > 0

    assert client.request("DELETE", "/auth/me", json={"password": "wrong-pass"}).status_code == 400
    assert client.request("DELETE", "/auth/me", json={"password": PASSWORD}).status_code == 204

    for model in (
        Transaction,
        Transfer,
        RecurringRule,
        Budget,
        SavingsGoal,
        Account,
        Category,
        ApiKey,
        PushSubscription,
    ):
        assert _count(model, me) == 0, model.__name__
    assert _count(BudgetAlert) == 1  # only the other user's alert is left
    with TestingSession() as db:
        assert db.get(User, me) is None
    # the session token no longer works, the email is free again
    assert client.get("/transactions").status_code == 401
    assert (
        TestClient(app).post("/auth/register", json={"email": "me@example.com", "password": PASSWORD}).status_code
        == 201
    )
    # the other user is untouched
    assert other.get("/transactions").json()["total"] >= 2
    assert len(other.get("/goals").json()[0]["contributions"]) == 2
    assert _count(RecurringRun) == other_runs


def test_login_locks_after_five_wrong_passwords(client):
    anon = TestClient(app)
    for _ in range(5):
        assert anon.post("/auth/login", json={"email": "me@example.com", "password": "nope-nope"}).status_code == 401
    r = anon.post("/auth/login", json={"email": "me@example.com", "password": PASSWORD})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert "Too many attempts" in r.json()["detail"]
    # another email is not affected
    new_client("second@example.com")
    assert anon.post("/auth/login", json={"email": "second@example.com", "password": PASSWORD}).status_code == 200


def test_successful_login_resets_failures(client):
    anon = TestClient(app)
    for _ in range(4):
        anon.post("/auth/login", json={"email": "me@example.com", "password": "nope-nope"})
    assert anon.post("/auth/login", json={"email": "me@example.com", "password": PASSWORD}).status_code == 200
    for _ in range(4):
        anon.post("/auth/login", json={"email": "me@example.com", "password": "nope-nope"})
    assert anon.post("/auth/login", json={"email": "me@example.com", "password": PASSWORD}).status_code == 200


def test_login_limit_per_ip(client):
    anon = TestClient(app)
    for i in range(20):
        anon.post("/auth/login", json={"email": f"x{i}@example.com", "password": "whatever1"})
    assert anon.post("/auth/login", json={"email": "me@example.com", "password": PASSWORD}).status_code == 429
    # a different visitor (Cloudflare in front of Render sends the real address)
    r = anon.post(
        "/auth/login", json={"email": "me@example.com", "password": PASSWORD}, headers={"True-Client-IP": "203.0.113.7"}
    )
    assert r.status_code == 200


def test_register_limit_per_ip():
    anon = TestClient(app)
    for i in range(10):
        assert anon.post("/auth/register", json={"email": f"u{i}@example.com", "password": PASSWORD}).status_code == 201
    assert anon.post("/auth/register", json={"email": "u99@example.com", "password": PASSWORD}).status_code == 429


def test_password_guessing_with_stolen_session_is_limited(client):
    for _ in range(5):
        r = client.post("/auth/change-password", json={"current_password": "guess-123", "new_password": "newpass123"})
        assert r.status_code == 400
    r = client.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": "newpass123"})
    assert r.status_code == 429
    assert client.request("DELETE", "/auth/me", json={"password": PASSWORD}).status_code == 429


def test_hook_limit_per_key(client):
    key = client.post("/api-keys", json={"name": "iPhone"}).json()["key"]
    for i in range(60):
        assert (
            client.post("/hooks/payment", headers={"X-Api-Key": key}, json={"amount": f"{i + 1} Kč"}).status_code == 200
        )
    assert client.post("/hooks/payment", headers={"X-Api-Key": key}, json={"amount": "1 Kč"}).status_code == 429


def test_contact_email_in_config(monkeypatch):
    anon = TestClient(app)
    monkeypatch.delenv("CONTACT_EMAIL", raising=False)
    monkeypatch.delenv("SMTP_FROM", raising=False)
    monkeypatch.delenv("SMTP_USER", raising=False)
    assert anon.get("/auth/config").json()["contact_email"] is None
    monkeypatch.setenv("SMTP_USER", "app@example.com")
    assert anon.get("/auth/config").json()["contact_email"] == "app@example.com"
    monkeypatch.setenv("CONTACT_EMAIL", "privacy@example.com")
    assert anon.get("/auth/config").json()["contact_email"] == "privacy@example.com"


def test_limiter_unit():
    limiter.reset()
    for _ in range(3):
        limiter.hit("t", "k", 3, 60)
    try:
        limiter.hit("t", "k", 3, 60)
        raise AssertionError("should be limited")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 429
    limiter.clear("t", "k")
    limiter.hit("t", "k", 3, 60)


def test_privacy_page_and_no_third_party_fonts():
    anon = TestClient(app)
    r = anon.get("/privacy")
    assert r.status_code == 200 and "GDPR" in r.text and "uoou.gov.cz" in r.text
    assert anon.get("/static/fonts/plex.css").status_code == 200
    assert anon.get("/static/fonts/ibm-plex-sans-cyrillic-wght-normal.woff2").status_code == 200
    for page in ("/", "/privacy", "/phone"):
        html = anon.get(page).text
        assert "googleapis" not in html and "gstatic" not in html, page


def test_pages_have_no_inline_scripts():
    """The Content-Security-Policy allows only script files from our server; an inline <script> would be blocked."""
    import re
    from pathlib import Path

    from app.main import CSP

    assert "script-src 'self';" in CSP
    static = Path(__file__).resolve().parent.parent / "app" / "static"
    for page in [*static.glob("*.html"), *static.glob("privacy/*.html")]:
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", page.read_text(encoding="utf-8")), page.name
