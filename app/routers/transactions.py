from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..auth import get_current_user
from ..database import get_db
from ..models import Category, Transaction, TransactionType, User
from ..schemas import TransactionCreate, TransactionOut, TransactionPage, TransactionUpdate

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


def _get_or_404(db: Session, tx_id: int, user: User) -> Transaction:
    tx = db.get(Transaction, tx_id, options=[joinedload(Transaction.category)])
    if not tx or tx.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")
    return tx


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    data: TransactionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    check_category(db, data.category_id, data.type, user)
    tx = Transaction(**data.model_dump(), user_id=user.id)
    db.add(tx)
    db.commit()
    return _get_or_404(db, tx.id, user)


@router.get("", response_model=TransactionPage)
def list_transactions(
    date_from: date | None = Query(None, description="YYYY-MM-DD, включительно"),
    date_to: date | None = Query(None, description="YYYY-MM-DD, включительно"),
    type: TransactionType | None = None,
    category_id: int | None = None,
    min_amount: Decimal | None = Query(None, ge=0),
    max_amount: Decimal | None = Query(None, ge=0),
    search: str | None = Query(None, description="Поиск по описанию"),
    sort: str = Query("-date", pattern="^-?(date|amount)$"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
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
        .options(joinedload(Transaction.category))
        .where(*filters)
        .order_by(order, Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = db.scalars(stmt).all()
    return TransactionPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{tx_id}", response_model=TransactionOut)
def get_transaction(tx_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get_or_404(db, tx_id, user)


@router.patch("/{tx_id}", response_model=TransactionOut)
def update_transaction(
    tx_id: int,
    data: TransactionUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tx = _get_or_404(db, tx_id, user)
    changes = data.model_dump(exclude_unset=True)
    for field in ("amount", "type", "date"):
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null")

    new_type = changes.get("type", tx.type)
    new_category = changes.get("category_id", tx.category_id)
    check_category(db, new_category, new_type, user)

    for key, value in changes.items():
        setattr(tx, key, value)
    db.commit()
    db.expire(tx)
    return _get_or_404(db, tx_id, user)


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(tx_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tx = _get_or_404(db, tx_id, user)
    db.delete(tx)
    db.commit()
