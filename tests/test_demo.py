"""The demo: a separate throwaway account with made-up data, without signing up."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.dates import today as local_today
from app.core.security import utcnow
from app.main import app
from app.models import ExchangeRate, Transaction, User
from app.routers import assistant as assistant_router
from app.services import demo
from app.services.texts import LANGS
from tests.helpers import TestingSession, new_client


def start(lang="cs"):
    c = TestClient(app)
    r = c.post("/auth/demo", json={"lang": lang})
    assert r.status_code == 201, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return c, r.json()["email"]


def test_demo_opens_with_data_on_every_screen():
    with TestingSession() as db:  # a cached rate: the test doesn't ask ČNB
        db.add(ExchangeRate(currency="EUR", date=local_today(), rate=24))
        db.commit()
    c, email = start()
    assert email.endswith("@demo.invalid")
    assert c.get("/auth/me").json()["lang"] == "cs"
    assert c.get("/transactions").json()["total"] > 100
    assert "Jídlo a potraviny" in {x["name"] for x in c.get("/categories").json()}
    assert len(c.get("/accounts").json()["accounts"]) == 3
    now = {"year": local_today().year, "month": local_today().month}
    assert len(c.get("/budgets", params=now).json()) == 3
    assert len(c.get("/recurring").json()) == 3
    assert len(c.get("/goals").json()) == 1


@pytest.mark.parametrize("lang", LANGS)
def test_demo_speaks_every_language(lang):
    c, _ = start(lang)
    names = [x["name"] for x in c.get("/categories").json()]
    assert len(names) == 10
    assert (lang == "ru") == any("а" <= ch <= "я" for n in names for ch in n.lower())


@pytest.mark.parametrize(
    "today", [date(2027, 1, 1), date(2027, 2, 28), date(2028, 2, 29), date(2026, 12, 31), date(2027, 8, 15)]
)
def test_demo_never_has_records_from_the_future(today):
    with TestingSession() as db:
        user = demo.create(db, "en", today)
        db.commit()
        mine = select(func.max(Transaction.date)).where(Transaction.user_id == user.id)
        assert db.scalar(mine) <= today


def test_recurring_payments_are_not_doubled():
    c, _ = start()
    before = c.get("/transactions").json()["total"]
    assert c.post("/recurring/apply").json()["created"] == 0
    assert c.get("/transactions").json()["total"] == before


def test_visitors_have_separate_demos():
    a, email_a = start()
    b, email_b = start()
    assert email_a != email_b
    before = b.get("/transactions").json()["total"]
    first = a.get("/transactions").json()["items"][0]["id"]
    assert b.delete(f"/transactions/{first}").status_code == 404
    assert a.delete(f"/transactions/{first}").status_code == 204
    assert b.get("/transactions").json()["total"] == before


def test_nobody_logs_in_to_a_demo_with_a_password():
    _, email = start()
    c = TestClient(app)
    for password in ("!", "", "password"):
        assert c.post("/auth/login", json={"email": email, "password": password}).status_code == 401


def test_demo_address_cannot_be_registered():
    r = TestClient(app).post("/auth/register", json={"email": "me@demo.invalid", "password": "secret123"})
    assert r.status_code == 422


def test_old_demos_are_deleted_and_real_people_stay():
    real = new_client("real@example.com")
    _, old = start()
    with TestingSession() as db:
        db.scalar(select(User).where(User.email == old)).created_at = utcnow() - timedelta(hours=26)
        db.scalar(select(User).where(User.email == "real@example.com")).created_at = utcnow() - timedelta(days=90)
        db.commit()
    _, fresh = start()  # a new demo sweeps out the expired ones
    with TestingSession() as db:
        assert set(db.scalars(select(User.email))) == {"real@example.com", fresh}
    assert real.get("/auth/me").status_code == 200


def test_demos_are_limited(monkeypatch):
    monkeypatch.setattr(demo, "MAX_ACTIVE", 1)
    start()
    assert TestClient(app).post("/auth/demo", json={"lang": "en"}).status_code == 503


def test_demo_has_fewer_assistant_questions(client):
    c, _ = start()
    assert c.get("/assistant").json()["daily_limit"] == assistant_router.DEMO_DAILY_LIMIT
    assert client.get("/assistant").json()["daily_limit"] == assistant_router.DAILY_LIMIT


def test_first_real_person_still_gets_old_records_after_a_demo():
    """Records from before accounts existed go to the first real account, not lost because of a demo."""
    start()
    with TestingSession() as db:
        db.add(Transaction(amount=100, type="expense", date=date(2026, 1, 1)))
        db.commit()
    assert new_client("first@example.com").get("/transactions").json()["total"] == 1
