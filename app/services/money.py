"""Money rules shared by several endpoints.

* Every operation belongs to an account; each account has its own currency.
* Each operation also stores `amount_base`: the same amount in the user's main currency,
  converted by the Czech National Bank rate of the operation's day. All totals, charts and
  budgets add up `amount_base`, so different currencies are never mixed.
* If the rate is not available yet (ČNB unreachable), `amount_base` stays empty and is
  filled in later (`fill_missing_base`); such operations are left out of totals meanwhile.
"""

from datetime import date
from decimal import Decimal

from fastapi import Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import Account, Budget, RecurringRule, Transaction, User
from app.services import rates

DEFAULT_ACCOUNT_NAME = "Основной"  # the first account's name; the app renames it to the user's language


def default_account(db: Session, user_id: int) -> Account:
    """The account operations go to when none is chosen: the first active one.
    Creates «Основной» (CZK) for users who don't have any account yet."""
    acc = db.scalar(
        select(Account)
        .where(Account.user_id == user_id, Account.archived.is_(False))
        .order_by(Account.position, Account.id)
        .limit(1)
    )
    if acc is None:
        acc = db.scalar(select(Account).where(Account.user_id == user_id).order_by(Account.id).limit(1))
    if acc is None:
        acc = Account(
            user_id=user_id,
            name=DEFAULT_ACCOUNT_NAME,
            currency="CZK",
            kind="card",
            initial_balance=Decimal(0),
            archived=False,
            position=0,
        )
        db.add(acc)
        db.flush()
    return acc


def resolve_account(db: Session, account_id: int | None, user: User, keep: int | None = None) -> Account:
    """The account for a new operation. Archived accounts take nothing new
    (except `keep`: the account an edited operation already is on)."""
    if account_id is None:
        return default_account(db, user.id)
    acc = db.get(Account, account_id)
    if not acc or acc.user_id != user.id:
        raise HTTPException(422, "Account does not exist")
    if acc.archived and acc.id != keep:
        raise HTTPException(422, "Account is archived — restore it to add operations")
    return acc


def base_amount(db: Session, amount: Decimal, currency: str, on: date, base: str = "CZK") -> Decimal:
    """The amount in the user's main currency (`base`), by ČNB rates of that day."""
    try:
        return rates.convert(db, amount, currency, base, on)
    except rates.RateUnavailable:
        raise HTTPException(503, f"Exchange rate for {currency} is not available yet, try again later") from None


def typed_amount(
    db: Session, amount: Decimal, typed: str | None, account_currency: str, on: date, base: str
) -> tuple[Decimal, Decimal]:
    """An amount typed in any currency (the app's forms use the main one) →
    (the amount in the account's currency, the amount in the main currency), by ČNB rates of `on`.
    The account keeps its real currency, so switching the main currency back loses nothing."""
    typed = typed or account_currency
    in_account = base_amount(db, amount, typed, on, account_currency)
    in_base = base_amount(db, amount, typed, on, base)
    if in_account <= 0:
        raise HTTPException(422, "The amount is too small for this account's currency")
    return in_account, in_base


def recompute_base(db: Session, user: User) -> int:
    """After the main currency changes: recount every operation's amount_base.
    Returns how many could not be converted yet (no rate) — backfill finishes them later."""
    missing = 0
    txs = db.scalars(
        select(Transaction).options(joinedload(Transaction.account)).where(Transaction.user_id == user.id)
    ).all()
    for tx in txs:
        currency = tx.account.currency if tx.account else "CZK"
        try:
            tx.amount_base = rates.convert(db, tx.amount, currency, user.base_currency, tx.date)
        except rates.RateUnavailable:
            tx.amount_base = None
            missing += 1
    return missing


def fill_missing_base(db: Session, user: User, limit: int = 300) -> int:
    """Convert operations whose amount in the main currency is still unknown (the rate was
    unavailable when they were saved or when the main currency changed).
    Returns how many are still without it. Cheap when there are none."""
    base = user.base_currency or "CZK"
    txs = db.scalars(
        select(Transaction)
        .options(joinedload(Transaction.account))
        .where(Transaction.user_id == user.id, Transaction.amount_base.is_(None))
        .limit(limit)
    ).all()
    if not txs:
        return 0
    left = 0
    for tx in txs:
        currency = tx.account.currency if tx.account else "CZK"
        try:
            tx.amount_base = rates.convert(db, tx.amount, currency, base, tx.date)
        except rates.RateUnavailable:
            left += 1
    db.commit()
    return left


def user_with_base(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> User:
    """Dependency for totals: first finish any conversions that are still missing."""
    fill_missing_base(db, user)
    return user


def backfill(db: Session) -> None:
    """Give every user an account and put old operations on it; fill missing CZK amounts.
    Runs at startup; cheap and safe to repeat."""
    user_ids = db.scalars(
        select(Transaction.user_id).where(Transaction.account_id.is_(None), Transaction.user_id.is_not(None)).distinct()
    ).all()
    rule_users = db.scalars(
        select(RecurringRule.user_id)
        .where(RecurringRule.account_id.is_(None), RecurringRule.user_id.is_not(None))
        .distinct()
    ).all()
    for uid in set(user_ids) | set(rule_users):
        acc = default_account(db, uid)
        db.execute(
            update(Transaction)
            .where(Transaction.user_id == uid, Transaction.account_id.is_(None))
            .values(account_id=acc.id)
        )
        db.execute(
            update(RecurringRule)
            .where(RecurringRule.user_id == uid, RecurringRule.account_id.is_(None))
            .values(account_id=acc.id)
        )
    # Operations whose main-currency amount couldn't be computed (ČNB was unreachable at the time).
    missing = db.scalars(
        select(Transaction)
        .options(joinedload(Transaction.account))
        .where(Transaction.amount_base.is_(None))
        .limit(5000)
    ).all()
    bases: dict[int | None, str] = {}
    for tx in missing:
        if tx.user_id not in bases:
            owner = db.get(User, tx.user_id) if tx.user_id else None
            bases[tx.user_id] = owner.base_currency if owner else "CZK"
        currency = tx.account.currency if tx.account else "CZK"
        try:
            tx.amount_base = rates.convert(db, tx.amount, currency, bases[tx.user_id], tx.date)
        except rates.RateUnavailable:
            pass
    db.commit()


def limit_in_base(db: Session, budget: Budget, base: str) -> Decimal:
    """A budget limit in the user's main currency (limits remember the currency they were set in)."""
    if budget.currency == base:
        return Decimal(budget.amount)
    try:
        return rates.convert(db, budget.amount, budget.currency, base)
    except rates.RateUnavailable:
        return Decimal(budget.amount)  # no rate at all: better the raw number than no budget
