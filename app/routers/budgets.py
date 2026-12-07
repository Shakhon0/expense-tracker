import calendar
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..auth import get_current_user
from ..database import get_db
from ..models import Budget, Category, Transaction, TransactionType, User
from ..schemas import BudgetSet, BudgetStatus

router = APIRouter(prefix="/budgets", tags=["budgets"])

# Budgets are in CZK; operations in other currencies count at the ČNB rate of their day.
BASE = func.coalesce(Transaction.amount_base, Transaction.amount)

WARNING_AT = 80  # percent


@router.get("", response_model=list[BudgetStatus])
def budgets_status(
    year: int = Query(..., ge=1970, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Все бюджеты и сколько по ним потрачено в выбранном месяце."""
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])

    spent_rows = db.execute(
        select(Transaction.category_id, func.sum(BASE))
        .where(
            Transaction.user_id == user.id,
            Transaction.type == TransactionType.expense,
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .group_by(Transaction.category_id)
    ).all()
    spent_by_cat = {cat_id: Decimal(total) for cat_id, total in spent_rows}

    budgets = db.scalars(
        select(Budget).options(joinedload(Budget.category)).where(Budget.user_id == user.id)
    ).all()
    result = []
    for b in budgets:
        spent = spent_by_cat.get(b.category_id, Decimal(0)).quantize(Decimal("0.01"))
        percent = float(spent / b.amount * 100) if b.amount else 0.0
        result.append(
            BudgetStatus(
                category_id=b.category_id,
                category_name=b.category.name,
                limit=b.amount,
                spent=spent,
                remaining=b.amount - spent,
                percent=round(percent, 1),
                status="over" if percent > 100 else "warning" if percent >= WARNING_AT else "ok",
            )
        )
    # most "dangerous" budgets first
    result.sort(key=lambda s: s.percent, reverse=True)
    return result


@router.put("/{category_id}", response_model=BudgetSet)
def set_budget(
    category_id: int, data: BudgetSet, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Задать или изменить месячный лимит для категории расходов."""
    category = db.get(Category, category_id)
    if not category or category.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    if category.type != TransactionType.expense:
        raise HTTPException(422, "Budgets can only be set for expense categories")

    budget = db.scalar(select(Budget).where(Budget.category_id == category_id))
    if budget:
        budget.amount = data.amount
    else:
        db.add(Budget(category_id=category_id, amount=data.amount, user_id=user.id))
    db.commit()
    return data


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(category_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    budget = db.scalar(
        select(Budget).where(Budget.category_id == category_id, Budget.user_id == user.id)
    )
    if not budget:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Budget not found")
    db.delete(budget)
    db.commit()
