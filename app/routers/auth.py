import hashlib
import secrets
from datetime import timedelta
import os

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import emailer, ratelimit
from ..ratelimit import client_ip, limiter
from ..auth import create_token, get_current_user, hash_password, utcnow, verify_password
from ..schemas import Currency
from ..i18n import LANGS
from ..database import get_db
from ..migrations import claim_orphans
from .accounts import backfill, recompute_base
from ..models import (
    Account,
    ApiKey,
    Budget,
    Category,
    GoalContribution,
    PasswordReset,
    RecurringRule,
    RecurringRun,
    SavingsGoal,
    Transaction,
    Transfer,
    User,
)

router = APIRouter(prefix="/auth", tags=["auth"])

RESET_TTL = timedelta(hours=1)
RESET_COOLDOWN = timedelta(minutes=1)  # don't send more than one email a minute per account


Lang = Literal[LANGS]  # ru, en, zh, es, hi, fr, ar, pt


class Credentials(BaseModel):
    # phone keyboards often add a space after an autocompleted email — strip it before checking
    email: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v)] = Field(
        min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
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


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.get("/config", response_model=AuthConfig)
def auth_config():
    """Что доступно на этом сервере (например, отправка писем для сброса пароля)."""
    contact = os.getenv("CONTACT_EMAIL") or os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or None
    return AuthConfig(password_reset_email=emailer.is_configured(), contact_email=contact,
                      operator_name=os.getenv("OPERATOR_NAME") or None,
                      shortcut_url=_shortcut_url())


def _shortcut_url() -> str | None:
    url = (os.getenv("SHORTCUT_URL") or "").strip()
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
        backfill(db)  # the claimed old operations go to the new «Основной» account
    return TokenOut(access_token=create_token(user.id), email=user.email)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    """Вход. После 5 неверных паролей к одному email вход для него закрывается на 15 минут,
    а с одного адреса можно не больше 20 попыток за 10 минут."""
    email = data.email.strip().lower()
    limiter.hit("login-ip", client_ip(request), *ratelimit.LOGIN_IP)
    limiter.check("login-fail", email, *ratelimit.LOGIN_FAILS)
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(data.password, user.password_hash):
        limiter.hit("login-fail", email, *ratelimit.LOGIN_FAILS)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    limiter.clear("login-fail", email)
    return TokenOut(access_token=create_token(user.id), email=user.email)


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)):
    return MeOut(id=user.id, email=user.email, base_currency=user.base_currency or "CZK", lang=user.lang or "ru")


@router.patch("/settings", response_model=SettingsOut)
def update_settings(data: SettingsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Основная валюта и язык интерфейса. Валюта: в ней показываются итоги, графики, бюджеты и общий остаток.
    При смене все операции пересчитываются по курсам ЧНБ на их даты.
    Лимиты бюджетов не пересчитываются — их стоит поправить вручную."""
    missing = 0
    if data.lang and data.lang != user.lang:
        user.lang = data.lang
        db.commit()
    if data.base_currency and data.base_currency != user.base_currency:
        user.base_currency = data.base_currency
        missing = recompute_base(db, user)
        db.commit()
    return SettingsOut(id=user.id, email=user.email, base_currency=user.base_currency, lang=user.lang,
                       not_converted=missing)


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(data: ForgotIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Отправить письмо со ссылкой для нового пароля.

    Ответ всегда одинаковый, есть такой аккаунт или нет, — чтобы по нему
    нельзя было узнать, чьи адреса зарегистрированы.
    """
    if not emailer.is_configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Password reset by email is not configured")
    limiter.hit("forgot-ip", client_ip(request), *ratelimit.FORGOT_IP)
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

    base = (os.getenv("APP_URL") or str(request.base_url)).rstrip("/")
    link = f"{base}/#reset={token}"
    text = (
        "Здравствуйте!\n\n"
        "Кто-то (надеемся, вы) попросил сменить пароль в «Мои деньги».\n"
        f"Чтобы задать новый пароль, откройте ссылку (действует 1 час):\n\n{link}\n\n"
        "Если вы не просили сменить пароль, просто проигнорируйте это письмо — "
        "ваш текущий пароль останется прежним."
    )
    html = (
        "<p>Здравствуйте!</p><p>Кто-то (надеемся, вы) попросил сменить пароль в «Мои деньги».</p>"
        f'<p><a href="{link}" style="display:inline-block;padding:12px 20px;background:#2F3DB8;color:#fff;'
        'border-radius:8px;text-decoration:none;font-weight:600">Задать новый пароль</a></p>'
        "<p>Ссылка действует 1 час. Если вы не просили сменить пароль, просто проигнорируйте это письмо.</p>"
    )
    background.add_task(emailer.send_email, user.email, "Сброс пароля — Мои деньги", text, html)
    return done


@router.post("/reset-password", response_model=TokenOut)
def reset_password(data: ResetIn, request: Request, db: Session = Depends(get_db)):
    """Задать новый пароль по ссылке из письма. Сразу выполняет вход."""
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
    """Сменить пароль, зная текущий. Входы на других устройствах после этого закроются."""
    _check_password(user, data.current_password, request)
    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = utcnow()
    db.commit()
    return TokenOut(access_token=create_token(user.id), email=user.email)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    data: DeleteIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Удалить аккаунт и все его данные навсегда: операции, счета, переводы, категории,
    бюджеты, регулярные платежи, цели, ключи. Нужен текущий пароль. Отменить нельзя."""
    _check_password(user, data.password, request)
    uid = user.id
    goal_ids = select(SavingsGoal.id).where(SavingsGoal.user_id == uid)
    rule_ids = select(RecurringRule.id).where(RecurringRule.user_id == uid)
    # Explicit order instead of relying on ON DELETE CASCADE: SQLite only enforces
    # foreign keys when asked to, and this must work the same everywhere.
    db.execute(delete(GoalContribution).where(GoalContribution.goal_id.in_(goal_ids)))
    db.execute(delete(RecurringRun).where(RecurringRun.rule_id.in_(rule_ids)))
    for model in (Transaction, Transfer, RecurringRule, Budget, SavingsGoal, Account, Category, ApiKey, PasswordReset):
        db.execute(delete(model).where(model.user_id == uid))
    db.execute(delete(User).where(User.id == uid))
    db.commit()
