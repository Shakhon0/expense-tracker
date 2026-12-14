"""Web Push: budget notifications on the phone or computer, even when the app is closed.

* The signing key pair (VAPID) is generated on first use and kept in the database (app_secrets),
  so it survives redeploys and needs no setup on Render.
* After an expense is saved, `check_budget` looks at that category's budget for the current month.
  The first time spending reaches 80 % and the first time it goes over 100 %, one notification is
  sent (each level once per budget per month, remembered in budget_alerts).
* Sending happens after the response (BackgroundTasks), so saving an expense stays fast.
  A device that unsubscribed (push service answers 404/410) is forgotten.
"""

import base64
import calendar
import json
import logging
import os
from datetime import date
from decimal import Decimal
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.dates import today
from app.models import AppSecret, Budget, BudgetAlert, PushSubscription, Transaction, TransactionType, User
from app.services import rates
from app.services.texts import tr

log = logging.getLogger("uvicorn.error")

# Only real push services: the server POSTs to the subscription address, so an arbitrary URL
# from a client must never be accepted (that would let anyone make the server call any site).
PUSH_HOSTS = (
    "fcm.googleapis.com",
    "push.apple.com",
    "push.services.mozilla.com",
    "notify.windows.com",
    "updates.push.services.mozilla.com",
)
LEVELS = (100, 80)  # checked from the highest: going straight past 100 % sends one notification


def allowed_endpoint(url: str) -> bool:
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(host == h or host.endswith("." + h) for h in PUSH_HOSTS)


# ---------------------------------------------------------------- keys


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def vapid_keys(db: Session) -> tuple[str, str]:
    """(private key PEM, public key for the browser). Created once, then read from the database."""
    private = db.get(AppSecret, "vapid_private")
    public = db.get(AppSecret, "vapid_public")
    if private and public:
        return private.value, public.value
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    pub = _b64(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    db.add_all([AppSecret(name="vapid_private", value=pem), AppSecret(name="vapid_public", value=pub)])
    try:
        db.commit()
    except IntegrityError:  # another worker created them at the same moment: use theirs
        db.rollback()
        return db.get(AppSecret, "vapid_private").value, db.get(AppSecret, "vapid_public").value
    return pem, pub


def _claims_sub() -> str:
    """Who to contact about our pushes (required by Apple and Mozilla)."""
    email = os.getenv("CONTACT_EMAIL") or os.getenv("SMTP_FROM") or os.getenv("SMTP_USER")
    return f"mailto:{email}" if email else os.getenv("PUBLIC_URL", "https://moi-dengi.onrender.com")


# ---------------------------------------------------------------- sending


def _send_one(sub: dict, payload: dict, private_pem: str) -> bool:
    """Deliver to one device. False → the device is gone and the subscription should be removed."""
    from py_vapid import Vapid02
    from pywebpush import WebPushException, webpush

    try:
        webpush(
            subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=Vapid02.from_pem(private_pem.encode()),
            vapid_claims={"sub": _claims_sub()},
            ttl=24 * 3600,
            timeout=10,
        )
        return True
    except WebPushException as exc:
        status = getattr(exc.response, "status_code", None)
        if status in (404, 410):
            return False
        log.warning("Push failed (%s) for %s", status, urlparse(sub["endpoint"]).hostname)
        return True
    except Exception as exc:  # network trouble: try again next time, never break the request
        log.warning("Push failed: %s", type(exc).__name__)
        return True


def deliver(subs: list[dict], payload: dict, private_pem: str, bind=None) -> None:
    """Runs after the response. Forgets devices that unsubscribed.
    `bind`: the database of the request that scheduled it (the app's own database by default)."""
    gone = [s["endpoint"] for s in subs if not _send_one(s, payload, private_pem)]
    if gone:
        with Session(bind) if bind is not None else SessionLocal() as db:
            for sub in db.scalars(select(PushSubscription).where(PushSubscription.endpoint.in_(gone))):
                db.delete(sub)
            db.commit()


def subscriptions(db: Session, user_id: int) -> list[dict]:
    return [
        {"endpoint": s.endpoint, "p256dh": s.p256dh, "auth": s.auth}
        for s in db.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id))
    ]


# ---------------------------------------------------------------- budgets


def _money(amount: Decimal, currency: str) -> str:
    whole = abs(amount) >= 1000
    text = f"{amount:,.0f}" if whole else f"{amount:,.2f}"
    return text.replace(",", " ") + " " + rates.CURRENCY_SYMBOLS.get(currency, currency)


def check_budget(db: Session, user: User, category_id: int | None, tx_date: date) -> tuple[list[dict], dict] | None:
    """After an expense: should a budget notification go out? Records it and returns (devices, message)."""
    if category_id is None:
        return None
    now = today()
    if (tx_date.year, tx_date.month) != (now.year, now.month):
        return None  # old months: the moment has passed, no point in a notification now
    budget = db.scalar(select(Budget).where(Budget.category_id == category_id, Budget.user_id == user.id))
    if budget is None:
        return None
    subs = subscriptions(db, user.id)
    if not subs:
        return None

    from app.services.money import limit_in_base  # avoid an import loop

    base = user.base_currency or "CZK"
    start = date(now.year, now.month, 1)
    end = date(now.year, now.month, calendar.monthrange(now.year, now.month)[1])
    spent = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount_base), 0)).where(
            Transaction.user_id == user.id,
            Transaction.category_id == category_id,
            Transaction.type == TransactionType.expense,
            Transaction.date >= start,
            Transaction.date <= end,
        )
    )
    spent = Decimal(spent)
    limit = limit_in_base(db, budget, base)
    if not limit or limit <= 0:
        return None
    percent = spent / limit * 100
    period = f"{now:%Y-%m}"

    reached = [lvl for lvl in LEVELS if (percent > lvl if lvl == 100 else percent >= lvl)]
    if not reached:
        return None
    already = set(
        db.scalars(select(BudgetAlert.level).where(BudgetAlert.budget_id == budget.id, BudgetAlert.period == period))
    )
    new = [lvl for lvl in reached if lvl not in already]
    if not new:
        return None
    for lvl in reached:  # past 100 % also counts as past 80 %: never send "80 %" afterwards
        if lvl not in already:
            db.add(BudgetAlert(budget_id=budget.id, period=period, level=lvl))
    try:
        db.commit()
    except IntegrityError:  # two expenses at the same moment: the other one sends it
        db.rollback()
        return None

    name = budget.category.name
    lang = user.lang
    if max(new) == 100:
        title = tr(lang, "push_over_title", name)
        body = tr(lang, "push_over_body", _money(spent, base), _money(limit, base))
    else:
        title = tr(lang, "push_warn_title", name, int(percent))
        body = tr(lang, "push_warn_body", _money(limit - spent, base))
    return subs, {"title": title, "body": body, "url": "/#budgets", "tag": f"budget-{budget.id}"}


def notify_after_expense(background, db: Session, user: User, tx: Transaction) -> None:
    """Call after saving an expense; schedules the notification if a limit was just reached."""
    if tx.type != TransactionType.expense or background is None:
        return
    try:
        found = check_budget(db, user, tx.category_id, tx.date)
    except Exception:  # a notification must never make saving an expense fail
        log.exception("Budget check failed")
        db.rollback()
        return
    if found:
        subs, payload = found
        private_pem, _ = vapid_keys(db)
        background.add_task(deliver, subs, payload, private_pem, db.get_bind())
