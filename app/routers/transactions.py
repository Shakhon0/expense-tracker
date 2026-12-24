"""Income and expense operations: list with filters and paging, create, edit, delete, quick suggestions."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dates import today
from app.core.security import get_current_user
from app.models import Category, RecurringRun, Transaction, TransactionType, User
from app.schemas import (
    PhraseDraft,
    PhraseIn,
    QuickSuggestion,
    TransactionCreate,
    TransactionOut,
    TransactionPage,
    TransactionUpdate,
)
from app.services import phrase
from app.services.money import base_amount, resolve_account, typed_amount, user_with_base
from app.services.push import notify_after_expense

router = APIRouter(prefix="/transactions", tags=["transactions"])


def check_category(db: Session, category_id: int | None, tx_type: TransactionType, user: User) -> None:
    """The category must exist, belong to this user and match income/expense."""
    if category_id is None:
        return
    category = db.get(Category, category_id)
    if not category or category.user_id != user.id:
        raise HTTPException(422, "Category does not exist")
    if category.type != tx_type:
        raise HTTPException(
            422,
            f"Category '{category.name}' is for {category.type.value}, not {tx_type.value}",
        )


TX_OPTIONS = (joinedload(Transaction.category), joinedload(Transaction.account))


def _get_or_404(db: Session, tx_id: int, user: User) -> Transaction:
    tx = db.get(Transaction, tx_id, options=list(TX_OPTIONS))
    if not tx or tx.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")
    return tx


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    data: TransactionCreate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    check_category(db, data.category_id, data.type, user)
    account = resolve_account(db, data.account_id, user)
    values = data.model_dump(exclude={"account_id", "currency"})
    values["amount"], amount_base = typed_amount(
        db, data.amount, data.currency, account.currency, data.date, user.base_currency
    )
    tx = Transaction(**values, user_id=user.id, account_id=account.id, amount_base=amount_base)
    db.add(tx)
    db.commit()
    notify_after_expense(background, db, user, tx)  # budget at 80 % / over the limit → notification
    return _get_or_404(db, tx.id, user)


@router.get("", response_model=TransactionPage)
def list_transactions(
    date_from: date | None = Query(None, description="YYYY-MM-DD, inclusive"),
    date_to: date | None = Query(None, description="YYYY-MM-DD, inclusive"),
    type: TransactionType | None = None,
    category_id: int | None = None,
    account_id: int | None = None,
    min_amount: Decimal | None = Query(None, ge=0),
    max_amount: Decimal | None = Query(None, ge=0),
    search: str | None = Query(None, description="Search in descriptions"),
    sort: str = Query("-date", pattern="^-?(date|amount)$"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(user_with_base),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must be <= date_to")

    filters = [Transaction.user_id == user.id]
    if date_from:
        filters.append(Transaction.date >= date_from)
    if date_to:
        filters.append(Transaction.date <= date_to)
    if type:
        filters.append(Transaction.type == type)
    if category_id is not None:
        filters.append(Transaction.category_id == category_id)
    if account_id is not None:
        filters.append(Transaction.account_id == account_id)
    if min_amount is not None:
        filters.append(Transaction.amount >= min_amount)
    if max_amount is not None:
        filters.append(Transaction.amount <= max_amount)
    if search:
        filters.append(Transaction.description.ilike(f"%{search}%"))

    total = db.scalar(select(func.count(Transaction.id)).where(*filters))

    column = Transaction.date if sort.lstrip("-") == "date" else Transaction.amount
    order = column.desc() if sort.startswith("-") else column.asc()
    stmt = (
        select(Transaction)
        .options(*TX_OPTIONS)
        .where(*filters)
        .order_by(order, Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = db.scalars(stmt).all()
    return TransactionPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/suggestions", response_model=list[QuickSuggestion])
def quick_suggestions(
    limit: int = Query(6, ge=1, le=20),
    days: int = Query(90, ge=7, le=365, description="How many recent days to look at"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Frequent operations for one-tap entry: the same type + category + note, with the amount
    from the last time. Operations created by recurring payments are left out: they add themselves."""
    since = today() - timedelta(days=days)
    auto_ids = select(RecurringRun.transaction_id).where(RecurringRun.transaction_id.is_not(None))
    rows = db.scalars(
        select(Transaction)
        .options(*TX_OPTIONS)
        .where(
            Transaction.user_id == user.id,
            Transaction.date >= since,
            Transaction.id.not_in(auto_ids),
        )
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(2000)
    ).all()

    groups: dict[tuple, dict] = defaultdict(lambda: {"count": 0})
    for i, tx in enumerate(rows):  # newest first, so the first hit holds the latest amount
        key = (tx.type, tx.category_id, tx.account_id, (tx.description or "").strip().lower())
        g = groups[key]
        if g["count"] == 0:
            g.update(tx=tx, recency=i)
        g["count"] += 1

    ranked = sorted(groups.values(), key=lambda g: (-g["count"], g["recency"]))[:limit]
    return [
        QuickSuggestion(
            type=g["tx"].type,
            category=g["tx"].category,
            description=(g["tx"].description or "").strip() or None,
            amount=g["tx"].amount,
            count=g["count"],
            account=g["tx"].account,
        )
        for g in ranked
    ]


@router.get("/descriptions", response_model=list[str])
def frequent_descriptions(
    q: str | None = Query(None, max_length=100),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Notes you have written before (most frequent first), for autocomplete."""
    filters = [Transaction.user_id == user.id, Transaction.description.is_not(None), Transaction.description != ""]
    if q:
        filters.append(Transaction.description.ilike(f"%{q}%"))
    rows = db.execute(
        select(Transaction.description, func.count(Transaction.id).label("n"))
        .where(*filters)
        .group_by(Transaction.description)
        .order_by(func.count(Transaction.id).desc(), Transaction.description)
        .limit(limit)
    ).all()
    return [r[0] for r in rows]


def draft_from_phrase(db: Session, user: User, text: str) -> PhraseDraft:
    """A phrase («вчера такси 12 долларов») read into a draft: the main currency, today and a category
    learned from the user's past operations fill in whatever wasn't said."""
    draft = phrase.parse(text, today())
    categories = db.scalars(select(Category).where(Category.user_id == user.id)).all()
    history = db.execute(
        select(Transaction.description, Transaction.category_id)
        .where(
            Transaction.user_id == user.id,
            Transaction.type == draft.type,
            Transaction.description.is_not(None),
            Transaction.category_id.is_not(None),
        )
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(500)
    ).all()
    category = phrase.choose_category(categories, [(d, c) for d, c in history], draft)
    return PhraseDraft(
        understood=draft.amount is not None,
        type=draft.type,
        amount=draft.amount,
        currency=draft.currency or user.base_currency,
        date=draft.date or today(),
        description=draft.description,
        category_id=category.id if category else None,
        category_name=category.name if category else None,
    )


@router.post("/parse", response_model=PhraseDraft)
def parse_phrase(data: PhraseIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Reads a spoken or typed phrase («сегодня купил кофе в Старбаксе 150 крон») into a draft operation.
    Nothing is saved: the app shows the draft and the person confirms it with POST /transactions."""
    return draft_from_phrase(db, user, data.text)


@router.get("/{tx_id}", response_model=TransactionOut)
def get_transaction(tx_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get_or_404(db, tx_id, user)


@router.patch("/{tx_id}", response_model=TransactionOut)
def update_transaction(
    tx_id: int,
    data: TransactionUpdate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tx = _get_or_404(db, tx_id, user)
    changes = data.model_dump(exclude_unset=True)
    typed = changes.pop("currency", None)  # the currency the new amount was typed in
    for field in ("amount", "type", "date"):
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null")

    new_type = changes.get("type", tx.type)
    new_category = changes.get("category_id", tx.category_id)
    check_category(db, new_category, new_type, user)
    if "account_id" in changes:
        changes["account_id"] = resolve_account(db, changes["account_id"], user, keep=tx.account_id).id

    for key, value in changes.items():
        setattr(tx, key, value)
    if {"amount", "date", "account_id"} & changes.keys():
        db.flush()
        db.refresh(tx, ["account"])
        account_currency = tx.account.currency if tx.account else "CZK"
        if "amount" in changes and typed:
            tx.amount, tx.amount_base = typed_amount(
                db, changes["amount"], typed, account_currency, tx.date, user.base_currency
            )
        else:
            tx.amount_base = base_amount(db, tx.amount, account_currency, tx.date, user.base_currency)
    db.commit()
    if {"amount", "type", "date", "category_id", "account_id"} & changes.keys():
        notify_after_expense(background, db, user, tx)
    db.expire(tx)
    return _get_or_404(db, tx_id, user)


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(tx_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tx = _get_or_404(db, tx_id, user)
    db.delete(tx)
    db.commit()
