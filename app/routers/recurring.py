"""Recurring payments (rent, subscriptions, salary): rules that create operations every month."""

import calendar
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dates import today as local_today
from app.core.security import get_current_user
from app.models import Account, RecurringRule, RecurringRun, Transaction, User
from app.routers.transactions import check_category
from app.schemas import RecurringApplyResult, RecurringCreate, RecurringOut, RecurringUpdate
from app.services import rates
from app.services.money import default_account, resolve_account, typed_amount

router = APIRouter(prefix="/recurring", tags=["recurring"])


def _date_in_month(year: int, month: int, day: int) -> date:
    """Day 31 in a 30-day month becomes the 30th, in February the 28th/29th."""
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _months(start: date, end: date):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _next_date(rule: RecurringRule, today: date) -> date | None:
    if not rule.active:
        return None
    y, m = today.year, today.month
    for _ in range(2):
        d = _date_in_month(y, m, rule.day_of_month)
        # today's payment is already created by apply_recurring, so "next" is strictly after today
        if d > today and d >= rule.start_date:
            return d
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return _date_in_month(y, m, rule.day_of_month)


def apply_recurring(db: Session, today: date | None = None, user_id: int | None = None) -> int:
    """Create every transaction that is due up to today and wasn't created yet.

    Safe to call many times: each (rule, month) pair is recorded in recurring_runs,
    so nothing is ever created twice.
    """
    today = today or local_today()
    created = 0
    stmt = select(RecurringRule).where(RecurringRule.active.is_(True))
    if user_id is not None:
        stmt = stmt.where(RecurringRule.user_id == user_id)
    rules = db.scalars(stmt).all()
    for rule in rules:
        done = set(db.scalars(select(RecurringRun.period).where(RecurringRun.rule_id == rule.id)).all())
        for y, m in _months(rule.start_date, today):
            period = f"{y}-{m:02d}"
            due = _date_in_month(y, m, rule.day_of_month)
            if period in done or due < rule.start_date or due > today:
                continue
            # an archived account takes nothing new: such payments go to the main account
            account = (
                rule.account
                if rule.account and not rule.account.archived
                else (default_account(db, rule.user_id) if rule.user_id else None)
            )
            try:
                owner = db.get(User, rule.user_id) if rule.user_id else None
                base = rates.convert(
                    db,
                    rule.amount,
                    account.currency if account else "CZK",
                    owner.base_currency if owner else "CZK",
                    due,
                )
            except rates.RateUnavailable:
                base = None  # filled in later by money.backfill
            tx = Transaction(
                amount=rule.amount,
                type=rule.type,
                date=due,
                description=rule.description,
                category_id=rule.category_id,
                account_id=account.id if account else None,
                amount_base=base,
                user_id=rule.user_id,
            )
            db.add(tx)
            db.flush()
            db.add(RecurringRun(rule_id=rule.id, period=period, transaction_id=tx.id))
            created += 1
    db.commit()
    return created


def _out(rule: RecurringRule) -> RecurringOut:
    out = RecurringOut.model_validate(rule)
    out.next_date = _next_date(rule, local_today())
    return out


def _get_or_404(db: Session, rule_id: int, user: User) -> RecurringRule:
    rule = db.get(
        RecurringRule, rule_id, options=[joinedload(RecurringRule.category), joinedload(RecurringRule.account)]
    )
    if not rule or rule.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recurring payment not found")
    return rule


@router.get("", response_model=list[RecurringOut])
def list_rules(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rules = db.scalars(
        select(RecurringRule)
        .options(joinedload(RecurringRule.category), joinedload(RecurringRule.account))
        .where(RecurringRule.user_id == user.id)
        .order_by(RecurringRule.active.desc(), RecurringRule.day_of_month)
    ).all()
    fallback = default_account(db, user.id).currency
    out = []
    for r in rules:
        item = _out(r)
        try:
            item.amount_base = rates.convert(
                db, r.amount, r.account.currency if r.account else fallback, user.base_currency
            )
        except rates.RateUnavailable:
            item.amount_base = None
        out.append(item)
    return out


@router.post("", response_model=RecurringOut, status_code=status.HTTP_201_CREATED)
def create_rule(data: RecurringCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Create a recurring payment. Operations are created from start_date: if the payment day is
    today, the operation appears at once, otherwise on the next payment day."""
    check_category(db, data.category_id, data.type, user)
    values = data.model_dump(exclude={"currency"})
    values["start_date"] = values["start_date"] or local_today()
    account = resolve_account(db, data.account_id, user)
    values["account_id"] = account.id
    # a payment is charged in the account's currency: an amount typed in another one is converted at today's rate
    values["amount"] = typed_amount(db, data.amount, data.currency, account.currency, local_today(), account.currency)[
        0
    ]
    rule = RecurringRule(**values, user_id=user.id)
    db.add(rule)
    db.commit()
    apply_recurring(db)
    return _out(_get_or_404(db, rule.id, user))


@router.patch("/{rule_id}", response_model=RecurringOut)
def update_rule(
    rule_id: int,
    data: RecurringUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Changes apply to future months; operations already created stay as they are."""
    rule = _get_or_404(db, rule_id, user)
    changes = data.model_dump(exclude_unset=True)
    typed = changes.pop("currency", None)
    for field in ("amount", "day_of_month", "active"):
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null")
    if "category_id" in changes:
        check_category(db, changes["category_id"], rule.type, user)
    if "account_id" in changes:
        changes["account_id"] = resolve_account(db, changes["account_id"], user, keep=rule.account_id).id
    if typed and changes.get("amount") is not None:
        account_id = changes.get("account_id", rule.account_id)
        account = db.get(Account, account_id) if account_id else default_account(db, user.id)
        changes["amount"] = typed_amount(
            db, changes["amount"], typed, account.currency, local_today(), account.currency
        )[0]
    for key, value in changes.items():
        setattr(rule, key, value)
    db.commit()
    apply_recurring(db)
    db.expire(rule)
    return _out(_get_or_404(db, rule_id, user))


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Deletes only the rule; operations already created stay in the history."""
    rule = _get_or_404(db, rule_id, user)
    for run in db.scalars(select(RecurringRun).where(RecurringRun.rule_id == rule_id)):
        db.delete(run)
    db.delete(rule)
    db.commit()


@router.post("/apply", response_model=RecurringApplyResult)
def apply_now(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Create every recurring operation that is due (the web app calls this when it opens)."""
    return RecurringApplyResult(created=apply_recurring(db, user_id=user.id))
