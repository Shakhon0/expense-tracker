import calendar
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from .. import rates
from ..auth import get_current_user
from .accounts import user_with_base
from ..database import get_db
from ..models import Budget, Category, Transaction, TransactionType, User
from ..schemas import BudgetSet, BudgetStatus

router = APIRouter(prefix="/budgets", tags=["budgets"])

# Spending is summed in the user's main currency (amount_base). A limit keeps the currency it was
# typed in and is converted to the main currency at today's ČNB rate when shown.
BASE = Transaction.amount_base  # not converted yet (no rate) → left out, see stats.py


def limit_in_base(db: Session, budget: Budget, base: str) -> Decimal:
    if budget.currency == base:
        return Decimal(budget.amount)
    try:
        return rates.convert(db, budget.amount, budget.currency, base)
    except rates.RateUnavailable:
        return Decimal(budget.amount)  # no rate at all: better the raw number than no budget

WARNING_AT = 80  # percent


@router.get("", response_model=list[BudgetStatus])
def budgets_status(
    year: int = Query(..., ge=1970, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(user_with_base),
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
    base = user.base_currency or "CZK"
    result = []
    for b in budgets:
        spent = spent_by_cat.get(b.category_id, Decimal(0)).quantize(Decimal("0.01"))
        limit = limit_in_base(db, b, base)
        percent = float(spent / limit * 100) if limit else 0.0
        result.append(
            BudgetStatus(
                category_id=b.category_id,
                category_name=b.category.name,
                limit=limit,
                limit_original=b.amount,
                limit_currency=b.currency,
                spent=spent,
                remaining=limit - spent,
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
    currency = user.base_currency or "CZK"  # the limit is typed in the current main currency
    if budget:
        budget.amount, budget.currency = data.amount, currency
    else:
        db.add(Budget(category_id=category_id, amount=data.amount, currency=currency, user_id=user.id))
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
