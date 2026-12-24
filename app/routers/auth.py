"""Accounts of people: sign up, sign in, settings (main currency, language),
password reset and change, account deletion."""

import hashlib
import logging
import os
import secrets
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.database import get_db
from app.core.legacy_schema import claim_orphans
from app.core.ratelimit import client_ip, limiter
from app.core.security import (
    create_token,
    get_current_user,
    hash_password,
    needs_rehash,
    utcnow,
    verify_password,
    waste_time,
)
from app.models import (
    Account,
    ApiKey,
    AssistantUsage,
    Budget,
    BudgetAlert,
    Category,
    GoalContribution,
    PasswordReset,
    PushSubscription,
    RecurringRule,
    RecurringRun,
    SavingsGoal,
    Transaction,
    Transfer,
    User,
)
from app.schemas import Currency
from app.services import mailer
from app.services.money import backfill, recompute_base
from app.services.texts import LANGS, tr

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("uvicorn.error")

RESET_TTL = timedelta(hours=1)
RESET_COOLDOWN = timedelta(minutes=1)  # don't send more than one email a minute per account


Lang = Literal[LANGS]  # ru, en, zh, es, hi, fr, ar, pt


class Credentials(BaseModel):
    # phone keyboards often add a space after an autocompleted email — strip it before checking
    email: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v)] = Field(
        min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    password: str = Field(min_length=8, max_length=128)
    lang: Lang | None = None  # interface language chosen on the sign-up screen


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: str


class MeOut(BaseModel):
    id: int
    email: str
    base_currency: str = "CZK"
    lang: str = "ru"


class SettingsIn(BaseModel):
    base_currency: Currency | None = None
    lang: Lang | None = None


class SettingsOut(MeOut):
    not_converted: int = 0  # operations waiting for an exchange rate (counted later)


class ForgotIn(BaseModel):
    email: str = Field(max_length=255)


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class ChangeIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class DeleteIn(BaseModel):
    password: str = Field(max_length=128)


class AuthConfig(BaseModel):
    password_reset_email: bool
    contact_email: str | None = None
    operator_name: str | None = None
    shortcut_url: str | None = None  # iCloud link to the ready-made Apple Pay shortcut
    say_shortcut_url: str | None = None  # iCloud link to the ready-made quick-entry shortcut
    assistant: bool = False  # ANTHROPIC_API_KEY is set


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.get("/config", response_model=AuthConfig)
def auth_config():
    """What this server supports (for example, password reset emails)."""
    contact = os.getenv("CONTACT_EMAIL") or os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or None
    return AuthConfig(
        password_reset_email=mailer.is_configured(),
        contact_email=contact,
        operator_name=os.getenv("OPERATOR_NAME") or None,
        shortcut_url=_shortcut_url("SHORTCUT_URL"),
        say_shortcut_url=_shortcut_url("SAY_SHORTCUT_URL"),
        assistant=bool(os.getenv("ANTHROPIC_API_KEY", "").strip()),
    )


def _shortcut_url(name: str) -> str | None:
    url = (os.getenv(name) or "").strip()
    return url if url.startswith("https://www.icloud.com/shortcuts/") else None


def _check_password(user: User, password: str, request: Request) -> None:
    """For actions that need the current password; limits guessing it with a stolen session."""
    key = f"user:{user.id}"
    limiter.check("password-check", key, *ratelimit.PASSWORD_CHECK)
    if not verify_password(password, user.password_hash):
        limiter.hit("password-check", key, *ratelimit.PASSWORD_CHECK)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(data: Credentials, request: Request, db: Session = Depends(get_db)):
    limiter.hit("register-ip", client_ip(request), *ratelimit.REGISTER_IP)
    email = data.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    is_first = db.scalar(select(func.count(User.id))) == 0
    user = User(email=email, password_hash=hash_password(data.password), lang=data.lang or "ru")
    db.add(user)
    db.flush()
    if is_first:
        # Data entered before accounts existed belongs to whoever registers first.
        claim_orphans(db.connection(), user.id)
    db.commit()
    if is_first:
        backfill(db)  # the claimed old operations go to the new main account
    return TokenOut(access_token=create_token(user.id), email=user.email)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    """Sign in. After 5 wrong passwords for one email, that email is locked for 15 minutes;
    one IP address gets at most 20 attempts per 10 minutes."""
    email = data.email.strip().lower()
    limiter.hit("login-ip", client_ip(request), *ratelimit.LOGIN_IP)
    limiter.check("login-fail", email, *ratelimit.LOGIN_FAILS)
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        waste_time(data.password)
    if not user or not verify_password(data.password, user.password_hash):
        limiter.hit("login-fail", email, *ratelimit.LOGIN_FAILS)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    limiter.clear("login-fail", email)
    if needs_rehash(user.password_hash):  # an account from before Argon2id
        user.password_hash = hash_password(data.password)
        db.commit()
    return TokenOut(access_token=create_token(user.id), email=user.email)


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)):
    return MeOut(id=user.id, email=user.email, base_currency=user.base_currency or "CZK", lang=user.lang or "ru")


@router.patch("/settings", response_model=SettingsOut)
def update_settings(data: SettingsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Main currency and interface language. Totals, charts, budgets and the overall balance use the
    main currency; when it changes, every operation is reconverted at the ČNB rate of its date.
    Budget limits keep their own currency and are converted when shown."""
    missing = 0
    if data.lang and data.lang != user.lang:
        user.lang = data.lang
        db.commit()
    if data.base_currency and data.base_currency != user.base_currency:
        user.base_currency = data.base_currency
        missing = recompute_base(db, user)
        db.commit()
    return SettingsOut(
        id=user.id, email=user.email, base_currency=user.base_currency, lang=user.lang, not_converted=missing
    )


def _site_url(request: Request) -> str:
    """This site's address for links in emails. Never taken from the request on a real server: the Host
    header is typed by the visitor, and a faked one would send the reset token to someone else's site."""
    known = os.getenv("APP_URL") or os.getenv("RENDER_EXTERNAL_URL")  # Render sets the second one itself
    if known:
        return known.rstrip("/")
    if request.url.hostname in ("localhost", "127.0.0.1", "testserver"):
        return str(request.base_url).rstrip("/")
    log.error("Set APP_URL: password reset emails need the site's address")
    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Password reset by email is not configured")


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(data: ForgotIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Send an email with a link to set a new password.

    The answer is the same whether the account exists or not, so it can't be
    used to find out which addresses are registered.
    """
    if not mailer.is_configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Password reset by email is not configured")
    limiter.hit("forgot-ip", client_ip(request), *ratelimit.FORGOT_IP)
    base = _site_url(request)
    done = {"detail": "If this email is registered, a reset link has been sent"}

    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if not user:
        return done
    last = db.scalar(select(func.max(PasswordReset.created_at)).where(PasswordReset.user_id == user.id))
    if last and utcnow() - last < RESET_COOLDOWN:
        return done

    token = secrets.token_urlsafe(32)
    db.add(PasswordReset(user_id=user.id, token_hash=_hash_token(token), expires_at=utcnow() + RESET_TTL))
    db.commit()

    link = f"{base}/#reset={token}"
    lang = user.lang
    text = (
        f"{tr(lang, 'reset_hello')}\n\n{tr(lang, 'reset_intro')}\n"
        f"{tr(lang, 'reset_open')}\n\n{link}\n\n{tr(lang, 'reset_ignore')}"
    )
    html = (
        f"<p>{tr(lang, 'reset_hello')}</p><p>{tr(lang, 'reset_intro')}</p>"
        f'<p><a href="{link}" style="display:inline-block;padding:12px 20px;background:#2F3DB8;color:#fff;'
        f'border-radius:8px;text-decoration:none;font-weight:600">{tr(lang, "reset_button")}</a></p>'
        f"<p>{tr(lang, 'reset_ignore')}</p>"
    )
    background.add_task(mailer.send_email, user.email, tr(lang, "reset_subject"), text, html, tr(lang, "app_name"))
    return done


@router.post("/reset-password", response_model=TokenOut)
def reset_password(data: ResetIn, request: Request, db: Session = Depends(get_db)):
    """Set a new password from the emailed link. Signs in right away."""
    limiter.hit("reset-ip", client_ip(request), *ratelimit.RESET_IP)
    reset = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == _hash_token(data.token)))
    if not reset or reset.used_at is not None or reset.expires_at < utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Reset link is invalid or expired")
    user = db.get(User, reset.user_id)
    now = utcnow()
    user.password_hash = hash_password(data.password)
    user.password_changed_at = now
    # This link and any other unused links for the account stop working.
    for r in db.scalars(select(PasswordReset).where(PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))):
        r.used_at = now
    db.commit()
    return TokenOut(access_token=create_token(user.id), email=user.email)


@router.post("/change-password", response_model=TokenOut)
def change_password(
    data: ChangeIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Change the password (the current one is required). Sign-ins on other devices are closed."""
    _check_password(user, data.current_password, request)
    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = utcnow()
    db.commit()
    return TokenOut(access_token=create_token(user.id), email=user.email)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    data: DeleteIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Delete the account and all its data for good: operations, accounts, transfers, categories,
    budgets and their sent alerts, recurring payments, goals, keys, notification subscriptions, assistant counters.
    Requires the current password. Cannot be undone."""
    _check_password(user, data.password, request)
    uid = user.id
    goal_ids = select(SavingsGoal.id).where(SavingsGoal.user_id == uid)
    rule_ids = select(RecurringRule.id).where(RecurringRule.user_id == uid)
    budget_ids = select(Budget.id).where(Budget.user_id == uid)
    # Explicit order instead of relying on ON DELETE CASCADE: SQLite only enforces
    # foreign keys when asked to, and this must work the same everywhere.
    db.execute(delete(GoalContribution).where(GoalContribution.goal_id.in_(goal_ids)))
    db.execute(delete(RecurringRun).where(RecurringRun.rule_id.in_(rule_ids)))
    db.execute(delete(BudgetAlert).where(BudgetAlert.budget_id.in_(budget_ids)))
    for model in (
        Transaction,
        Transfer,
        RecurringRule,
        Budget,
        SavingsGoal,
        Account,
        Category,
        ApiKey,
        PasswordReset,
        PushSubscription,
        AssistantUsage,
    ):
        db.execute(delete(model).where(model.user_id == uid))
    db.execute(delete(User).where(User.id == uid))
    db.commit()
