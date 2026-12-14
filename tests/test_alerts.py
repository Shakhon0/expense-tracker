"""Crashes reach the owner (Telegram), visitors get a calm 500, alerts are throttled."""

import time

from fastapi.testclient import TestClient

from app.main import app
from app.services import monitoring as alerts


def _boom():
    raise RuntimeError("secret user note must not leak")


app.add_api_route("/__boom", _boom, include_in_schema=False)


def test_crash_sends_one_alert_without_user_data(monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "TELEGRAM_TOKEN", "t")
    monkeypatch.setattr(alerts, "TELEGRAM_CHAT", "1")
    monkeypatch.setattr(alerts, "_post_telegram", lambda text: sent.append(text))
    alerts.reset()
    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/__boom")
    assert r.status_code == 500
    assert "сервер" in r.json()["detail"]
    assert "secret" not in r.text
    c.get("/__boom")  # same error again → no second message
    for _ in range(50):
        if sent:
            break
        time.sleep(0.02)
    assert len(sent) == 1
    assert "GET /__boom" in sent[0] and "RuntimeError" in sent[0]
    assert "secret" not in sent[0]


def test_alerts_off_without_settings(monkeypatch):
    monkeypatch.setattr(alerts, "TELEGRAM_TOKEN", "")
    alerts.reset()
    assert alerts.notify("X", "GET /") is False


def test_sentry_starts_with_a_real_looking_dsn(monkeypatch):
    """Regression: a bad init option crashed the whole app on Render as soon as SENTRY_DSN was set."""
    monkeypatch.setattr(alerts, "SENTRY_DSN", "https://abc123@o1.ingest.de.sentry.io/1")
    assert alerts.init_sentry() is True


def test_broken_sentry_does_not_stop_the_app(monkeypatch):
    import sentry_sdk

    monkeypatch.setattr(alerts, "SENTRY_DSN", "https://abc123@o1.ingest.de.sentry.io/1")
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: (_ for _ in ()).throw(TypeError("Unknown option")))
    assert alerts.init_sentry() is False
