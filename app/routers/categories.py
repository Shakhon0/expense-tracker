"""Income and expense categories (each user has their own list)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import Budget, Category, RecurringRule, TransactionType, User
from app.schemas import CategoryCreate, CategoryOut, CategoryUpdate

router = APIRouter(prefix="/categories", tags=["categories"])


def _name_taken(db: Session, user: User, name: str, type_, except_id: int | None = None) -> bool:
    """«Еда» and «еда» are the same category (compared in Python: SQLite only lowercases Latin)."""
    rows = db.execute(
        select(Category.id, Category.name).where(Category.user_id == user.id, Category.type == type_)
    ).all()
    return any(n.casefold() == name.casefold() and i != except_id for i, n in rows)


def _get_or_404(db: Session, category_id: int, user: User) -> Category:
    category = db.get(Category, category_id)
    if not category or category.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    return category


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(data: CategoryCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if _name_taken(db, user, data.name, data.type):
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    category = Category(name=data.name.strip(), type=data.type, user_id=user.id)
    db.add(category)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    db.refresh(category)
    return category


@router.get("", response_model=list[CategoryOut])
def list_categories(
    type: TransactionType | None = Query(None, description="income / expense"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Category).where(Category.user_id == user.id).order_by(Category.type, Category.name)
    if type:
        stmt = stmt.where(Category.type == type)
    return db.scalars(stmt).all()


@router.get("/{category_id}", response_model=CategoryOut)
def get_category(category_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get_or_404(db, category_id, user)


@router.patch("/{category_id}", response_model=CategoryOut)
def rename_category(
    category_id: int, data: CategoryUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    category = _get_or_404(db, category_id, user)
    if _name_taken(db, user, data.name, category.type, except_id=category.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    category.name = data.name.strip()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    db.refresh(category)
    return category


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    category = _get_or_404(db, category_id, user)
    # Transactions stay, they just lose their category.
    for tx in category.transactions:
        tx.category_id = None
    # SQLite doesn't enforce ON DELETE rules by default, so clean up explicitly.
    for budget in db.scalars(select(Budget).where(Budget.category_id == category_id)):
        db.delete(budget)
    for rule in db.scalars(select(RecurringRule).where(RecurringRule.category_id == category_id)):
        rule.category_id = None
    db.delete(category)
    db.commit()
