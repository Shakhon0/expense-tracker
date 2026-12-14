import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.security import utcnow
from app.main import app
from app.routers import auth as auth_router
from app.services import mailer
from tests.helpers import new_client


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "is_configured", lambda: True)
    monkeypatch.setattr(
        mailer, "send_email", lambda to, subject, text, html=None, sender_name=None: sent.append((to, text)) or True
    )
    return sent


def link_token(text):
    return re.search(r"#reset=([\w-]+)", text).group(1)


def test_reset_not_available_without_smtp(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    anon = TestClient(app)
    assert anon.get("/auth/config").json()["password_reset_email"] is False
    assert anon.post("/auth/forgot-password", json={"email": "a@b.cz"}).status_code == 503


def test_forgot_and_reset_password(outbox, monkeypatch):
    me = new_client("me@x.cz", "oldpassword")
    old_token = me.headers["Authorization"]
    anon = TestClient(app)
    assert anon.get("/auth/config").json()["password_reset_email"] is True

    # unknown email: same answer, nothing sent
    r = anon.post("/auth/forgot-password", json={"email": "nobody@x.cz"})
    assert r.status_code == 202 and outbox == []

    r = anon.post("/auth/forgot-password", json={"email": " ME@x.cz "})
    assert r.status_code == 202 and len(outbox) == 1 and outbox[0][0] == "me@x.cz"
    token = link_token(outbox[0][1])

    anon.post("/auth/forgot-password", json={"email": "me@x.cz"})  # within a minute: no second email
    assert len(outbox) == 1

    assert anon.post("/auth/reset-password", json={"token": "x" * 40, "password": "newpassword1"}).status_code == 400
    assert anon.post("/auth/reset-password", json={"token": token, "password": "short"}).status_code == 422

    later = utcnow() + timedelta(seconds=5)  # the reset happens a few seconds after the old login
    monkeypatch.setattr(auth_router, "utcnow", lambda: later)
    r = anon.post("/auth/reset-password", json={"token": token, "password": "newpassword1"})
    assert r.status_code == 200
    # link works only once
    assert anon.post("/auth/reset-password", json={"token": token, "password": "another123"}).status_code == 400

    assert anon.post("/auth/login", json={"email": "me@x.cz", "password": "oldpassword"}).status_code == 401
    assert anon.post("/auth/login", json={"email": "me@x.cz", "password": "newpassword1"}).status_code == 200
    # the old session (e.g. on a lost phone) is logged out
    assert anon.get("/auth/me", headers={"Authorization": old_token}).status_code == 401


def test_expired_link(outbox, monkeypatch):
    new_client("me@x.cz")
    anon = TestClient(app)
    anon.post("/auth/forgot-password", json={"email": "me@x.cz"})
    token = link_token(outbox[0][1])
    monkeypatch.setattr(auth_router, "utcnow", lambda: utcnow() + timedelta(hours=2))
    assert anon.post("/auth/reset-password", json={"token": token, "password": "newpassword1"}).status_code == 400


def test_change_password():
    me = new_client("me@x.cz", "oldpassword")
    r = me.post("/auth/change-password", json={"current_password": "wrong", "new_password": "newpassword1"})
    assert r.status_code == 400
    r = me.post("/auth/change-password", json={"current_password": "oldpassword", "new_password": "newpassword1"})
    assert r.status_code == 200
    me.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    assert me.get("/auth/me").status_code == 200
    assert TestClient(app).post("/auth/login", json={"email": "me@x.cz", "password": "newpassword1"}).status_code == 200
