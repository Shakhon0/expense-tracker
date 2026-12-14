"""Numbers for the home screen and charts: monthly totals, per-category breakdown, trends, calendar."""

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dates import today as local_today
from app.models import Category, Transaction, TransactionType, User
from app.schemas import Balance, CategoryStat, DayStat, MonthlyStats, MonthTrend
from app.services.money import user_with_base
from app.services.texts import tr

router = APIRouter(prefix="/stats", tags=["stats"])

# All totals are in the user's main currency: the amount converted at the ČNB rate of the
# operation's day. An operation not converted yet (no rate) is left out — never counted with
# its own number under another currency's sign. `not_converted` tells the page about them.
BASE = Transaction.amount_base

CENT = Decimal("0.01")


def _money(value) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


def _sum_by_type(db: Session, *filters) -> tuple[Decimal, Decimal, int]:
    stmt = select(
        func.sum(case((Transaction.type == TransactionType.income, BASE), else_=0)),
        func.sum(case((Transaction.type == TransactionType.expense, BASE), else_=0)),
        func.count(Transaction.id),
    ).where(*filters)
    income, expense, count = db.execute(stmt).one()
    return _money(income), _money(expense), count


def _by_category(
    db: Session, tx_type: TransactionType, total: Decimal, *filters, lang: str = "ru"
) -> list[CategoryStat]:
    stmt = (
        select(
            Transaction.category_id,
            Category.name,
            func.sum(BASE),
            func.count(Transaction.id),
        )
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(Transaction.type == tx_type, *filters)
        .group_by(Transaction.category_id, Category.name)
        .order_by(func.sum(BASE).desc())
    )
    result = []
    for cat_id, name, amount, count in db.execute(stmt):
        amount = _money(amount)
        percent = float(amount / total * 100) if total else 0.0
        result.append(
            CategoryStat(
                category_id=cat_id,
                category_name=name or tr(lang, "no_category"),
                total=amount,
                count=count,
                percent=round(percent, 2),
            )
        )
    return result


@router.get("/balance", response_model=Balance)
def get_balance(
    date_from: date | None = Query(None, description="If omitted, from the very beginning"),
    date_to: date | None = Query(None, description="If omitted, up to and including today"),
    db: Session = Depends(get_db),
    user: User = Depends(user_with_base),
):
    filters = [Transaction.user_id == user.id]
    if date_from:
        filters.append(Transaction.date >= date_from)
    if date_to:
        filters.append(Transaction.date <= date_to)
    income, expense, _ = _sum_by_type(db, *filters)
    return Balance(income=income, expense=expense, balance=income - expense)


@router.get("/monthly", response_model=MonthlyStats)
def monthly_stats(
    year: int = Query(..., ge=1970, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(user_with_base),
):
    days_in_month = calendar.monthrange(year, month)[1]
    start, end = date(year, month, 1), date(year, month, days_in_month)
    filters = (Transaction.user_id == user.id, Transaction.date >= start, Transaction.date <= end)

    income, expense, count = _sum_by_type(db, *filters)

    # For the current month, average over days elapsed so far, not the whole month.
    today = local_today()
    if start <= today <= end:
        days = today.day
    elif start > today:
        days = 0
    else:
        days = days_in_month

    return MonthlyStats(
        year=year,
        month=month,
        income=income,
        expense=expense,
        balance=income - expense,
        transactions_count=count,
        expenses_by_category=_by_category(db, TransactionType.expense, expense, *filters, lang=user.lang),
        income_by_category=_by_category(db, TransactionType.income, income, *filters, lang=user.lang),
        daily_avg_expense=_money(expense / days) if days else _money(0),
        not_converted=db.scalar(
            select(func.count()).select_from(Transaction).where(*filters, Transaction.amount_base.is_(None))
        )
        or 0,
    )


@router.get("/trend", response_model=list[MonthTrend])
def monthly_trend(
    months: int = Query(6, ge=1, le=36, description="How many recent months to show"),
    db: Session = Depends(get_db),
    user: User = Depends(user_with_base),
):
    """Income and expenses per month for the last N months (for charts)."""
    today = local_today()
    result = []
    y, m = today.year, today.month
    for _ in range(months):
        start = date(y, m, 1)
        end = date(y, m, calendar.monthrange(y, m)[1])
        income, expense, _ = _sum_by_type(
            db, Transaction.user_id == user.id, Transaction.date >= start, Transaction.date <= end
        )
        result.append({"month": f"{y}-{m:02d}", "income": income, "expense": expense, "balance": income - expense})
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(result))


@router.get("/daily", response_model=list[DayStat])
def daily_stats(
    year: int = Query(..., ge=1970, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(user_with_base),
):
    """Income and expenses for each day of a month (only days with operations), for the calendar."""
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    rows = db.execute(
        select(
            Transaction.date,
            func.sum(case((Transaction.type == TransactionType.income, BASE), else_=0)),
            func.sum(case((Transaction.type == TransactionType.expense, BASE), else_=0)),
            func.count(Transaction.id),
        )
        .where(Transaction.user_id == user.id, Transaction.date >= start, Transaction.date <= end)
        .group_by(Transaction.date)
        .order_by(Transaction.date)
    ).all()
    return [DayStat(date=d, income=_money(i), expense=_money(e), count=c) for d, i, e, c in rows]
