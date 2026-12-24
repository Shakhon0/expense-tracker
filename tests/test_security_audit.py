"""Regression tests for the security audit of 24 December 2026: each one failed before its fix."""

import base64
import hashlib
import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.core.ratelimit import BAD_KEY_IP, LONGEST, limiter
from app.main import app
from app.models import User
from app.routers import assistant as assistant_router
from app.routers import auth
from app.services import assistant, monitoring
from tests.helpers import TestingSession, new_client


def stored_hash(email="me@example.com") -> str:
    with TestingSession() as db:
        return db.query(User).filter_by(email=email).one().password_hash


# ---------------------------------------------------------------- passwords


def test_passwords_use_argon2id_with_owasp_settings(client):
    assert stored_hash().startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert security.verify_password("secret123", stored_hash())
    assert not security.verify_password("secret124", stored_hash())
    assert not security.verify_password("x", "$argon2id$broken") and not security.verify_password("x", "junk")


def test_an_old_pbkdf2_password_still_works_and_is_upgraded(client):
    salt = b"0123456789abcdef"
    digest = hashlib.pbkdf2_hmac("sha256", b"secret123", salt, 390_000)
    old = f"pbkdf2_sha256$390000${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"
    with TestingSession() as db:
        db.query(User).update({"password_hash": old})
        db.commit()
    c = TestClient(app)
    assert c.post("/auth/login", json={"email": "me@example.com", "password": "wrong-one"}).status_code == 401
    assert stored_hash() == old
    assert c.post("/auth/login", json={"email": "me@example.com", "password": "secret123"}).status_code == 200
    assert stored_hash().startswith("$argon2id$")
    assert client.get("/auth/me").status_code == 200  # other devices stay signed in


def test_an_unknown_email_costs_as_much_time_as_a_known_one(client, monkeypatch):
    checks = []
    monkeypatch.setattr(security, "verify_password", lambda p, h: checks.append(h) or False)
    monkeypatch.setattr(auth, "verify_password", security.verify_password)
    c = TestClient(app)
    for email in ("me@example.com", "nobody@example.com"):
        c.post("/auth/login", json={"email": email, "password": "wrong-one"})
    assert len(checks) == 2 and all(h.startswith("$argon2id$") for h in checks)


def test_reset_link_ignores_a_faked_host(client, monkeypatch):
    sent = []
    monkeypatch.setattr(auth.mailer, "is_configured", lambda: True)
    monkeypatch.setattr(auth.mailer, "send_email", lambda *a: sent.append(a))
    for name in ("APP_URL", "RENDER_EXTERNAL_URL"):
        monkeypatch.delenv(name, raising=False)
    ask = {"json": {"email": "me@example.com"}, "headers": {"Host": "evil.example"}}
    assert TestClient(app).post("/auth/forgot-password", **ask).status_code == 503 and not sent
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://moi-dengi.onrender.com")
    assert TestClient(app).post("/auth/forgot-password", **ask).status_code == 202
    assert "https://moi-dengi.onrender.com/#reset=" in sent[0][2] and "evil" not in str(sent[0])


# ---------------------------------------------------------------- limits


def test_huge_requests_are_refused_before_they_are_read():
    c = TestClient(app)
    big = b'{"email":"' + b"x" * 1_000_000 + b'"}'
    assert c.post("/auth/login", content=big).status_code == 413

    def chunks():  # no Content-Length: counted while it arrives
        for _ in range(100):
            yield b"x" * 10_000

    r = c.post("/auth/login", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert c.post("/auth/login", content=b"{}", headers={"Content-Length": "-5"}).status_code == 413


def test_import_still_takes_a_big_file(client):
    rows = "date,type,amount,description\n" + "".join(f"2026-01-01,expense,{i},{'x' * 200}\n" for i in range(1, 2001))
    assert len(rows) > 400_000
    r = client.post("/import/transactions", content=rows.encode(), headers={"Content-Type": "text/csv"})
    assert r.status_code == 200, r.text


def test_guessing_personal_keys_is_limited_and_leaves_no_trace(client):
    good = client.post("/api-keys", json={"name": "iPhone"}).json()["key"]
    c = TestClient(app)
    codes = [
        c.post("/hooks/payment", json={"amount": "1"}, headers={"X-Api-Key": f"md_{i}"}).status_code
        for i in range(BAD_KEY_IP[0] + 5)
    ]
    assert codes.count(401) == BAD_KEY_IP[0] and codes[-1] == 429
    assert len([k for k in limiter._hits if k[0] in ("bad-key-ip", "hook-key")]) == 1
    limiter.reset()
    assert c.post("/hooks/payment", json={"amount": "1"}, headers={"X-Api-Key": good}).status_code == 200


def test_limiter_forgets_old_keys(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("app.core.ratelimit.time.monotonic", lambda: now[0])
    limiter._next_sweep = 0
    for i in range(50):
        limiter.hit("login-fail", f"user{i}", 5, 900)
    now[0] += LONGEST + 1
    limiter.hit("login-fail", "last", 5, 900)
    assert len(limiter._hits) == 1
    limiter._next_sweep = 0


@pytest.fixture
def slow_assistant(monkeypatch):
    app.dependency_overrides[assistant_router.get_client] = lambda: object()
    monkeypatch.setattr(assistant, "ask", lambda *a: "ok")
    yield
    app.dependency_overrides.pop(assistant_router.get_client, None)


QUESTION = {"messages": [{"role": "user", "content": "?"}]}


def test_the_whole_server_has_a_daily_ceiling(client, slow_assistant, monkeypatch):
    monkeypatch.setattr(assistant_router, "TOTAL_DAILY_LIMIT", 2)
    assert client.post("/assistant/ask", json=QUESTION).status_code == 200
    assert new_client("two@example.com").post("/assistant/ask", json=QUESTION).status_code == 200
    r = new_client("three@example.com").post("/assistant/ask", json=QUESTION)
    assert r.status_code == 503 and r.json()["detail"] == "Assistant is unavailable"


def test_the_question_is_counted_before_it_is_asked(client, monkeypatch):
    """Two questions at once with one left: the second must be refused while the first is still running."""
    monkeypatch.setattr(assistant_router, "DAILY_LIMIT", 1)
    app.dependency_overrides[assistant_router.get_client] = lambda: object()
    inner = []

    def ask(*a):
        inner.append(client.post("/assistant/ask", json=QUESTION).status_code)
        return "ok"

    monkeypatch.setattr(assistant, "ask", ask)
    try:
        assert client.post("/assistant/ask", json=QUESTION).status_code == 200
        assert inner == [429]
    finally:
        app.dependency_overrides.pop(assistant_router.get_client, None)


# ---------------------------------------------------------------- browser and monitoring


def test_the_voice_button_may_use_the_microphone_on_this_site_only():
    policy = TestClient(app).get("/").headers["permissions-policy"]
    assert "microphone=(self)" in policy and "camera=()" in policy


def test_crash_reports_carry_no_personal_data(monkeypatch):
    import sentry_sdk
    from sentry_sdk.transport import Transport

    events, done = [], threading.Event()
    # put together here, so a match below is a leaked value, not this test's source code in the report
    secret, email, ip, token = (
        "-".join(["Hunter2", "secret"]),
        "@".join(["e", "x.cz"]),
        ".".join("5678"),
        "tok" + "9" * 9,
    )

    class Catch(Transport):
        def capture_envelope(self, envelope):
            events.append(b"".join(i.get_bytes() for i in envelope.items))
            done.set()

    real_init = sentry_sdk.init
    monkeypatch.setattr(monitoring, "SENTRY_DSN", "https://abc123@o1.ingest.de.sentry.io/1")
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: real_init(**kw, transport=Catch))
    try:
        assert monitoring.init_sentry() is True

        def crash(data, request, db):
            typed_password = data.password  # noqa: F841 - a local variable, as in the real login
            raise RuntimeError("boom")

        monkeypatch.setattr(auth.limiter, "check", lambda *a: crash(auth.LoginIn(email=email, password=secret), 0, 0))
        c = TestClient(app, raise_server_exceptions=False)
        body = {"email": email, "password": secret}
        c.post("/auth/login", json=body, headers={"True-Client-IP": ip, "Authorization": f"Bearer {token}"})
        sentry_sdk.flush(2)
        report = b"\n".join(events)
        assert done.wait(2) and b"boom" in report
        for private in (secret, email, ip, token):
            assert private.encode() not in report, private
    finally:
        real_init()  # switch Sentry off again


def test_every_dependency_is_pinned():
    lines = (Path(__file__).resolve().parent.parent / "requirements.txt").read_text().splitlines()
    packages = [ln for ln in lines if ln and not ln.lstrip().startswith("#")]
    assert len(packages) > 20 and all("==" in ln for ln in packages)
    assert json.dumps(packages)
