"""Automatic payments: Apple Pay (iPhone Shortcuts automation) and Android automations.

Apple gives no app access to Wallet transactions, but the Shortcuts app has a «Transaction»
automation: right after you pay with Apple Pay it can send the amount, merchant and card name
to a URL. That URL is POST /hooks/payment, authorised with a personal key (not your password).

Android has no such trigger; apps like MacroDroid/Tasker can forward the payment notification
text to the same URL (field "text").

POST /hooks/say is the quick button: an iPhone shortcut (Action button, back tap, Siri, Lock Screen)
listens to a phrase, sends it here and shows the `message` it gets back. The app doesn't open.
"""

import hashlib
import os
import re
import secrets
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.database import get_db
from app.core.dates import today as local_today
from app.core.ratelimit import client_ip, limiter
from app.core.security import get_current_user, utcnow
from app.models import Account, ApiKey, Transaction, TransactionType, User
from app.routers.transactions import _get_or_404 as get_transaction
from app.routers.transactions import create_transaction, draft_from_phrase
from app.schemas import (
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyOut,
    PaymentHook,
    PaymentHookResult,
    SayHook,
    SayHookResult,
    TransactionCreate,
)
from app.services import rates
from app.services.money import base_amount, default_account
from app.services.push import notify_after_expense
from app.services.texts import tr

router = APIRouter(tags=["automations"])

KEY_PREFIX = "md_"
MAX_KEYS = 10
APP_TZ = ZoneInfo(os.getenv("APP_TZ", "Europe/Prague"))
DUPLICATE_WINDOW = timedelta(minutes=3)

CURRENCY_PATTERNS = [  # order matters: specific marks before the bare "$"
    ("CZK", r"kč|kc\b|czk"),
    ("EUR", r"€|eur\b|euro"),
    ("KZT", r"₸|kzt|тг|tenge|тенге"),
    ("GBP", r"£|gbp"),
    ("CHF", r"\bchf\b"),
    ("PLN", r"zł|\bzl\b|pln"),
    ("HUF", r"\bft\b|huf"),
    ("TRY", r"₺|\btry\b|\btl\b"),
    ("CNY", r"cn¥|cny|rmb|元|yuan"),
    ("JPY", r"jp¥|jpy|円|\byen\b"),
    ("KRW", r"₩|krw|원"),
    ("UAH", r"₴|uah|грн"),
    ("UZS", r"uzs|so[ʻ']m|сум"),
    ("KGS", r"kgs|\bсом\b"),
    ("GEL", r"₾|\bgel\b|lari"),
    ("USD", r"us\$|\$|usd"),
]
NUMBER = re.compile(r"\d[\d\s  .,']*")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# ---------------------------------------------------------------- parsing


def detect_currency(text: str) -> str | None:
    low = text.lower()
    for code, pattern in CURRENCY_PATTERNS:
        if re.search(pattern, low):
            return code
    return None


def parse_money(value: str | float | int) -> tuple[Decimal, str | None]:
    """'149,90 Kč' → (149.90, 'CZK'); '€1,234.50' → (1234.50, 'EUR'); 12.5 → (12.50, None)."""
    if isinstance(value, (int, float)):
        amount = Decimal(str(value))
        currency = None
    else:
        text = str(value)
        currency = detect_currency(text)
        match = NUMBER.search(text)
        if not match:
            raise ValueError("no amount")
        raw = re.sub(r"[\s  ']", "", match.group()).rstrip(".,")
        if "," in raw and "." in raw:
            # the separator that comes last is the decimal one
            if raw.rfind(",") > raw.rfind("."):
                raw = raw.replace(".", "").replace(",", ".")
            else:
                raw = raw.replace(",", "")
        elif raw.count(",") + raw.count(".") > 1:
            raw = raw.replace(",", "").replace(".", "")  # 1.234.567 / 1,234,567
        else:
            sep = "," if "," in raw else "." if "." in raw else None
            if sep and len(raw.split(sep)[1]) == 3:
                raw = raw.replace(sep, "")  # 1,234 / 1.234 = thousands
            else:
                raw = raw.replace(",", ".")
        try:
            amount = Decimal(raw)
        except InvalidOperation:
            raise ValueError("bad amount") from None
    amount = abs(amount).quantize(Decimal("0.01"))
    if amount == 0:
        raise ValueError("zero amount")
    return amount, currency


def pick_account(db: Session, user: User, card: str | None) -> Account:
    """The account whose «card in Wallet» matches the card name; otherwise the default one."""
    if card:
        name = card.lower().strip()
        accounts = db.scalars(
            select(Account)
            .where(Account.user_id == user.id, Account.archived.is_(False))
            .order_by(Account.position, Account.id)
        ).all()
        for acc in accounts:
            wc = (acc.wallet_card or "").lower().strip()
            if wc and (wc in name or name in wc):
                return acc
        for acc in accounts:
            if acc.name.lower() in name or name in acc.name.lower():
                return acc
    return default_account(db, user.id)


def guess_category(db: Session, user: User, merchant: str | None, tx_type) -> int | None:
    """Same merchant as before → same category as last time."""
    if not merchant:
        return None
    rows = db.execute(
        select(Transaction.description, Transaction.category_id)
        .where(
            Transaction.user_id == user.id,
            Transaction.type == tx_type,
            Transaction.category_id.is_not(None),
            Transaction.description.is_not(None),
        )
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(1000)
    ).all()
    wanted = merchant.casefold().strip()
    # compared in Python so that «ПЯТЁРОЧКА» = «Пятёрочка» also on SQLite
    return next((cat for desc, cat in rows if desc.casefold().strip() == wanted), None)


# ---------------------------------------------------------------- keys


def user_from_key(
    request: Request,
    authorization: str | None = Header(None),
    x_api_key: str | None = Header(None),
    db: Session = Depends(get_db),
) -> User:
    key = x_api_key
    if not key and authorization and authorization.lower().startswith("bearer "):
        key = authorization[7:].strip()
    if not key or not key.startswith(KEY_PREFIX):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Personal key is missing", headers={"WWW-Authenticate": "Bearer"}
        )
    ip = client_ip(request)
    limiter.check("bad-key-ip", ip, *ratelimit.BAD_KEY_IP)
    api_key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(key)))
    if not api_key:
        limiter.hit("bad-key-ip", ip, *ratelimit.BAD_KEY_IP)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Personal key is wrong or was deleted", headers={"WWW-Authenticate": "Bearer"}
        )
    limiter.hit("hook-key", str(api_key.id), *ratelimit.HOOK_KEY)
    api_key.last_used_at = utcnow()
    user = db.get(User, api_key.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return user


@router.get("/api-keys", response_model=list[ApiKeyOut])
def list_keys(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.id)).all()


@router.post("/api-keys", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
def create_key(data: ApiKeyCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """A personal key for automations. The key is shown once; the server keeps only its hash."""
    count = db.scalar(select(func.count(ApiKey.id)).where(ApiKey.user_id == user.id))
    if count >= MAX_KEYS:
        raise HTTPException(409, f"Too many keys (max {MAX_KEYS}) — delete an old one")
    key = KEY_PREFIX + secrets.token_urlsafe(24)
    api_key = ApiKey(user_id=user.id, name=data.name, prefix=key[:10], key_hash=hash_key(key))
    db.add(api_key)
    db.commit()
    db.refresh(api_key)
    return ApiKeyCreated(**ApiKeyOut.model_validate(api_key).model_dump(), key=key)


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_key(key_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    api_key = db.get(ApiKey, key_id)
    if not api_key or api_key.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Key not found")
    db.delete(api_key)
    db.commit()


# ---------------------------------------------------------------- the hook


@router.post("/hooks/payment", response_model=PaymentHookResult)
def payment_hook(
    data: PaymentHook, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(user_from_key)
):
    """Record a payment from Apple Pay (Shortcuts → Automation → Transaction) or an Android automation.

    At minimum: amount ("149,90 Kč") or text (a notification text containing the amount).
    The account is chosen by card name (the account's "Card in Wallet" field), the category is the one
    used last time at the same shop. The same payment repeated within 3 minutes is not duplicated."""
    raw = data.amount if data.amount not in (None, "") else data.text
    if raw in (None, ""):
        raise HTTPException(422, "Send amount (or text with the amount)")
    try:
        amount, currency = parse_money(raw)
    except ValueError:
        raise HTTPException(422, f"Could not read the amount from {str(raw)[:60]!r}") from None
    if data.currency:
        currency = detect_currency(data.currency) or data.currency.upper()[:3]
    if amount >= Decimal("10000000000"):
        raise HTTPException(422, "Amount is too large")

    merchant = (data.merchant or "").strip() or None
    description = merchant or ((data.text or "").strip()[:100] or None)
    account = pick_account(db, user, data.card)
    day = data.date or local_today()

    # Paid in another currency than the card's (e.g. € abroad with a CZK card): convert by ČNB.
    if currency and currency != account.currency and currency in rates.CURRENCIES:
        original = f"{amount} {rates.CURRENCY_SYMBOLS.get(currency, currency)}"
        amount = base_amount(db, amount, currency, day, account.currency)
        description = f"{description} ({original})" if description else original

    source = (data.source or ("android" if data.text and not data.merchant else "apple_pay"))[:20]
    recent = db.scalar(
        select(Transaction)
        .where(
            Transaction.user_id == user.id,
            Transaction.amount == amount,
            Transaction.type == data.type,
            Transaction.account_id == account.id,
            Transaction.source == source,
            Transaction.created_at >= utcnow() - DUPLICATE_WINDOW,
            (Transaction.description == description) if description else Transaction.description.is_(None),
        )
        .limit(1)
    )
    if recent:
        db.commit()  # save last_used_at
        return PaymentHookResult(status="duplicate", transaction=get_transaction(db, recent.id, user))

    tx = Transaction(
        user_id=user.id,
        amount=amount,
        type=data.type,
        date=day,
        description=description[:255] if description else None,
        category_id=guess_category(db, user, merchant, data.type),
        account_id=account.id,
        amount_base=base_amount(db, amount, account.currency, day, user.base_currency),
        source=source,
        created_at=utcnow(),
    )
    db.add(tx)
    db.commit()
    notify_after_expense(background, db, user, tx)  # budget at 80 % / over the limit → notification
    return PaymentHookResult(status="created", transaction=get_transaction(db, tx.id, user))


def _spoken_amount(amount: Decimal, currency: str) -> str:
    """1250.50, CZK → «1 250,50 Kč» (no-break spaces); whole amounts lose the «,00»."""
    text = f"{amount:,.2f}".removesuffix(".00").replace(",", "\u00a0").replace(".", ",")
    return f"{text}\u00a0{rates.CURRENCY_SYMBOLS.get(currency, currency)}"


@router.post("/hooks/say", response_model=SayHookResult)
def say_hook(
    data: SayHook,
    request: Request,
    background: BackgroundTasks,
    authorization: str | None = Header(None),
    x_api_key: str | None = Header(None),
    db: Session = Depends(get_db),
):
    """Record an operation from one spoken phrase and say what was recorded.

    The shortcut shows `message` whatever happens, so errors carry a readable one too. The key can
    only add operations: the answer never contains anything but the operation just added."""
    try:
        user = user_from_key(request, authorization, x_api_key, db)
    except HTTPException as e:
        key = "say_bad_key" if e.status_code == 401 else "say_error"
        return JSONResponse({"status": "error", "message": tr(data.lang, key)}, e.status_code, e.headers)
    lang = user.lang
    draft = draft_from_phrase(db, user, data.text) if data.text.strip() else None
    if draft is None or not draft.understood:
        db.commit()  # save last_used_at
        return SayHookResult(status="not_understood", message=tr(lang, "say_no_amount", data.text.strip()[:80] or "…"))
    try:
        tx = create_transaction(
            TransactionCreate(
                amount=draft.amount,
                currency=draft.currency,
                type=draft.type,
                date=draft.date,
                description=draft.description,
                category_id=draft.category_id,
            ),
            background,
            db,
            user,
        )
    except (HTTPException, ValidationError):  # no exchange rate now, an absurd amount
        db.rollback()
        return JSONResponse({"status": "error", "message": tr(lang, "say_error")}, 422)
    sign = "−" if draft.type == TransactionType.expense else "+"
    parts = [sign + _spoken_amount(draft.amount, draft.currency), draft.category_name, draft.description]
    if draft.date != local_today():
        parts.append(f"{draft.date:%d.%m.%Y}")
    return SayHookResult(
        status="created",
        message=tr(lang, "say_saved", " · ".join(p for p in parts if p)),
        transaction_id=tx.id,
    )
