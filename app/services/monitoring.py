"""Tell the owner when the server breaks.

Both channels are off until their settings are filled in on Render:
- SENTRY_DSN                              → every crash goes to sentry.io with its full trace;
- TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID   → a short message to your Telegram.

No user data is sent: only the method, the path and the type of the error.
"""

import logging
import os
import threading
import time
import urllib.parse
import urllib.request

log = logging.getLogger("uvicorn.error")

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT = os.getenv("TELEGRAM_CHAT_ID", "").strip()
SENTRY_DSN = os.getenv("SENTRY_DSN", "").strip()
NO_PERSONAL_DATA = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "off"}},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "gen_ai": {"inputs": False, "outputs": False},
    "database_query_data": False,
    "stack_frame_variables": False,
}
SAME_ALERT_EVERY = 10 * 60  # seconds: one message per kind of error, not a flood

_last_sent: dict[str, float] = {}
_lock = threading.Lock()


def init_sentry() -> bool:
    if not SENTRY_DSN:
        return False
    try:
        import sentry_sdk
    except ImportError:
        log.warning("SENTRY_DSN is set but sentry-sdk is not installed")
        return False
    try:
        # sentry-sdk 3 collects almost everything unless told not to: the visitor's address, request
        # bodies and local variables (on the login page those hold the password) and AI conversations.
        sentry_sdk.init(
            dsn=SENTRY_DSN,
            traces_sample_rate=0.0,
            environment=os.getenv("RENDER_SERVICE_NAME", "local"),
            max_request_body_size="never",
            data_collection=NO_PERSONAL_DATA,
        )
    except Exception as exc:  # monitoring must never stop the app from starting
        log.warning("Sentry could not start: %s: %s", type(exc).__name__, exc)
        return False
    log.info("Sentry is on")
    return True


def _should_send(key: str, now: float) -> bool:
    with _lock:
        last = _last_sent.get(key)
        if last is not None and now - last < SAME_ALERT_EVERY:
            return False
        _last_sent[key] = now
        return True


def _post_telegram(text: str) -> None:
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": TELEGRAM_CHAT, "text": text}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=10).read()  # nosec B310 - fixed https address
    except Exception as exc:  # an alert must never break the app
        log.warning("Telegram alert failed: %s", type(exc).__name__)


def notify(kind: str, where: str, detail: str = "") -> bool:
    """Send one short alert; returns True if it was sent (or queued)."""
    if not (TELEGRAM_TOKEN and TELEGRAM_CHAT):
        return False
    if not _should_send(f"{kind}|{where}", time.time()):
        return False
    text = f"⚠️ «Мои деньги»: ошибка на сервере\n{where}\n{kind}"
    if detail:
        text += f"\n{detail[:300]}"
    threading.Thread(target=_post_telegram, args=(text,), daemon=True).start()
    return True


def reset() -> None:
    with _lock:
        _last_sent.clear()
