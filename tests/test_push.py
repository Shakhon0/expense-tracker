"""Budget notifications: Web Push subscriptions and the 80 % / 100 % alerts."""

import base64
from datetime import timedelta

import pytest

from app.core.dates import today
from app.services import push
from tests.helpers import lang_client, new_client

APPLE = "https://web.push.apple.com/QGuQyavXutnMH-test"
SUB = {"endpoint": APPLE, "keys": {"p256dh": "B" + "x" * 86, "auth": "a" * 22}}


@pytest.fixture
def sent(monkeypatch):
    """Instead of calling Apple/Google: remember what would be sent."""

    class Box(list):
        alive: dict

    box = Box()

    def fake(sub, payload, private_pem):
        assert "PRIVATE KEY" in private_pem
        box.append((sub["endpoint"], payload))
        return box_alive.get(sub["endpoint"], True)

    box_alive = {}
    monkeypatch.setattr(push, "_send_one", fake)
    box.alive = box_alive
    return box


def test_server_key_is_created_once_and_kept(client):
    k1 = client.get("/push/key").json()["public_key"]
    k2 = client.get("/push/key").json()["public_key"]
    assert k1 == k2
    raw = base64.urlsafe_b64decode(k1 + "=" * (-len(k1) % 4))
    assert len(raw) == 65 and raw[0] == 4  # uncompressed P-256 point, what browsers expect


def test_only_real_push_services_are_accepted(client, sent):
    for bad in ("https://evil.example.com/x", "http://web.push.apple.com/x", "https://push.apple.com.evil.io/x"):
        r = client.post("/push/subscribe", json={**SUB, "endpoint": bad})
        assert r.status_code == 422, bad
    assert sent == []
    for good in (
        APPLE,
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/x",
    ):
        assert push.allowed_endpoint(good), good


def test_subscribing_sends_a_test_notification_in_the_users_language(sent):
    c = lang_client("en", "push-en@example.com")
    r = c.post("/push/subscribe", json=SUB)
    assert r.status_code == 201
    assert sent == [
        (
            APPLE,
            {
                "title": "Notifications are on",
                "body": "We’ll tell you when a budget reaches 80% and 100% of its limit.",
                "url": "/#budgets",
                "tag": "push-on",
            },
        )
    ]
    assert c.post("/push/status", json={"endpoint": APPLE}).json() == {"on": True}
    assert c.post("/push/unsubscribe", json={"endpoint": APPLE}).status_code == 204
    assert c.post("/push/status", json={"endpoint": APPLE}).json() == {"on": False}


def _budget(c, amount="1000"):
    cat = c.post("/categories", json={"name": "Еда", "type": "expense"}).json()["id"]
    assert c.put(f"/budgets/{cat}", json={"amount": amount}).status_code == 200
    return cat


def _spend(c, cat, amount, day=None):
    r = c.post(
        "/transactions",
        json={"amount": amount, "type": "expense", "category_id": cat, "date": (day or today()).isoformat()},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_warning_at_80_and_over_the_limit_each_once_a_month(client, sent):
    client.post("/push/subscribe", json=SUB)
    sent.clear()
    cat = _budget(client)
    _spend(client, cat, "500")
    assert sent == []  # 50 %
    _spend(client, cat, "350")
    assert len(sent) == 1
    title, body = sent[0][1]["title"], sent[0][1]["body"]
    assert title == "Еда: потрачено 85% лимита" and body == "Осталось 150.00 Kč до конца месяца"
    _spend(client, cat, "10")
    assert len(sent) == 1  # 86 %: already told about 80 %
    _spend(client, cat, "200")
    assert len(sent) == 2
    assert sent[1][1]["title"] == "Еда: лимит превышен"
    assert sent[1][1]["body"] == "Потрачено 1 060 Kč из 1 000 Kč"
    _spend(client, cat, "10")
    assert len(sent) == 2  # over again: no repeats this month


def test_jumping_straight_over_the_limit_sends_one_notification(client, sent):
    client.post("/push/subscribe", json=SUB)
    sent.clear()
    cat = _budget(client)
    _spend(client, cat, "1200")
    assert [p["title"] for _, p in sent] == ["Еда: лимит превышен"]
    _spend(client, cat, "1")
    assert len(sent) == 1  # and no "80 %" afterwards


def test_no_notification_for_past_months_or_without_a_budget_or_device(client, sent):
    cat = _budget(client)
    _spend(client, cat, "900")
    assert sent == []  # no device subscribed
    client.post("/push/subscribe", json=SUB)
    sent.clear()
    _spend(client, cat, "5000", day=today().replace(day=1) - timedelta(days=1))
    assert sent == []  # last month
    other = client.post("/categories", json={"name": "Кино", "type": "expense"}).json()["id"]
    _spend(client, other, "99999")
    assert sent == []  # no budget for this category


def test_editing_an_expense_can_reach_the_limit(client, sent):
    client.post("/push/subscribe", json=SUB)
    sent.clear()
    cat = _budget(client)
    tx = _spend(client, cat, "100")
    assert client.patch(f"/transactions/{tx}", json={"amount": "950"}).status_code == 200
    assert [p["title"] for _, p in sent] == ["Еда: потрачено 95% лимита"]


def test_apple_pay_payment_triggers_the_check(client, sent):
    client.post("/push/subscribe", json=SUB)
    sent.clear()
    cat = _budget(client)
    _spend(client, cat, "700")
    # the hook puts the next payment at this shop in the same category as last time
    first = client.post(
        "/transactions",
        json={
            "amount": "1",
            "type": "expense",
            "category_id": cat,
            "date": today().isoformat(),
            "description": "Albert",
        },
    )
    assert first.status_code == 201
    key = client.post("/api-keys", json={"name": "iPhone"}).json()["key"]
    r = client.post("/hooks/payment", json={"amount": "150 Kč", "merchant": "Albert"}, headers={"X-Api-Key": key})
    assert r.status_code == 200 and r.json()["transaction"]["category"]["id"] == cat
    assert [p["title"] for _, p in sent] == ["Еда: потрачено 85% лимита"]


def test_a_device_that_unsubscribed_is_forgotten(client, sent):
    client.post("/push/subscribe", json=SUB)
    sent.clear()
    sent.alive[APPLE] = False  # the push service answers 410 Gone
    cat = _budget(client)
    _spend(client, cat, "900")
    assert len(sent) == 1
    assert client.post("/push/status", json={"endpoint": APPLE}).json() == {"on": False}


def test_a_device_follows_whoever_logged_in_last(client, sent):
    client.post("/push/subscribe", json=SUB)
    other = new_client("second@example.com")
    other.post("/push/subscribe", json=SUB)
    assert client.post("/push/status", json={"endpoint": APPLE}).json() == {"on": False}
    assert other.post("/push/status", json={"endpoint": APPLE}).json() == {"on": True}
    sent.clear()
    cat = _budget(client)
    _spend(client, cat, "900")
    assert sent == []  # the phone now belongs to the other account


def test_users_cannot_switch_off_someone_elses_device(client, sent):
    client.post("/push/subscribe", json=SUB)
    other = new_client("third@example.com")
    assert other.post("/push/unsubscribe", json={"endpoint": APPLE}).status_code == 204
    assert client.post("/push/status", json={"endpoint": APPLE}).json() == {"on": True}


def test_real_sending_handles_a_gone_device(client, monkeypatch):
    """_send_one itself: 410 from the push service → False, network error → True (try later)."""
    from pywebpush import WebPushException

    from tests.helpers import TestingSession

    with TestingSession() as db:
        pem, _ = push.vapid_keys(db)

    class Resp:
        status_code = 410

    def gone(**kw):
        raise WebPushException("gone", response=Resp())

    monkeypatch.setattr("pywebpush.webpush", gone)
    sub = {"endpoint": APPLE, "p256dh": "x", "auth": "y"}
    assert push._send_one(sub, {"title": "t"}, pem) is False

    def offline(**kw):
        raise ConnectionError("no network")

    monkeypatch.setattr("pywebpush.webpush", offline)
    assert push._send_one(sub, {"title": "t"}, pem) is True


def test_a_real_push_is_signed_with_our_key_and_encrypted(client, monkeypatch):
    """The message a push service gets: RFC 8292 VAPID header signed by the key the browser was given."""
    import jwt
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    public = client.get("/push/key").json()["public_key"]
    from tests.helpers import TestingSession

    with TestingSession() as db:
        pem, _ = push.vapid_keys(db)
    browser = ec.generate_private_key(ec.SECP256R1())
    p256dh = (
        base64.urlsafe_b64encode(
            browser.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        )
        .decode()
        .rstrip("=")
    )
    seen = {}

    class Resp:
        status_code, text, content, headers = 201, "", b"", {}

    def post(url, data=None, headers=None, timeout=None, **kw):
        seen.update(url=url, data=data, headers=headers)
        return Resp()

    monkeypatch.setattr("requests.post", post)
    sub = {"endpoint": APPLE, "p256dh": p256dh, "auth": "MDEyMzQ1Njc4OWFiY2RlZg"}
    assert push._send_one(sub, {"title": "Еда: лимит превышен"}, pem) is True
    assert seen["headers"]["content-encoding"] == "aes128gcm"
    assert "Еда".encode() not in seen["data"]  # encrypted for the device
    auth = seen["headers"]["authorization"]
    token, key = auth.removeprefix("vapid t=").split(",k=")
    assert key == public
    point = base64.urlsafe_b64decode(public + "=" * (-len(public) % 4))
    claims = jwt.decode(
        token,
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point),
        algorithms=["ES256"],
        audience="https://web.push.apple.com",
    )
    assert claims["sub"].startswith(("mailto:", "https://"))
