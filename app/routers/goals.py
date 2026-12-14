"""Savings goals: «30 000 Kč for a laptop by May» with progress and a monthly plan."""

from datetime import date
from decimal import ROUND_CEILING, Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.dates import today as local_today
from app.core.security import get_current_user
from app.models import GoalContribution, SavingsGoal, User
from app.schemas import ContributionCreate, ContributionOut, GoalCreate, GoalOut, GoalUpdate

router = APIRouter(prefix="/goals", tags=["savings goals"])
CENT = Decimal("0.01")


def months_between(today: date, target: date) -> int:
    """Full months from today until the target date (at least 1 if the date is still ahead).

    Example: Dec 7 → May 31 = 6 months to put money aside (Dec … May); Dec 7 → May 1 = 5."""
    if target < today:
        return 0
    months = (target.year - today.year) * 12 + (target.month - today.month)
    if target.day >= today.day:
        months += 1
    return max(months, 1)


def goal_out(goal: SavingsGoal, today: date | None = None) -> GoalOut:
    today = today or local_today()
    saved = sum((c.amount for c in goal.contributions), Decimal(0)).quantize(CENT)
    remaining = max(goal.target_amount - saved, Decimal(0)).quantize(CENT)
    percent = float(saved / goal.target_amount * 100) if goal.target_amount else 0.0
    months_left = monthly = None
    if goal.target_date:
        months_left = months_between(today, goal.target_date)
        if remaining > 0:
            monthly = (
                remaining
                if months_left == 0
                else (remaining / months_left).quantize(Decimal("1"), rounding=ROUND_CEILING)
            )
        else:
            monthly = Decimal(0)
    return GoalOut(
        id=goal.id,
        name=goal.name,
        target_amount=goal.target_amount,
        currency=goal.currency,
        target_date=goal.target_date,
        archived=goal.archived,
        saved=saved,
        remaining=remaining,
        percent=round(max(percent, 0.0), 1),
        reached=saved >= goal.target_amount,
        months_left=months_left,
        monthly_needed=monthly,
        contributions=[ContributionOut.model_validate(c) for c in reversed(goal.contributions)],
    )


def _get_or_404(db: Session, goal_id: int, user: User) -> SavingsGoal:
    goal = db.get(SavingsGoal, goal_id, options=[selectinload(SavingsGoal.contributions)])
    if not goal or goal.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Goal not found")
    return goal


@router.get("", response_model=list[GoalOut])
def list_goals(include_archived: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = (
        select(SavingsGoal)
        .options(selectinload(SavingsGoal.contributions))
        .where(SavingsGoal.user_id == user.id)
        .order_by(SavingsGoal.archived, SavingsGoal.target_date.is_(None), SavingsGoal.target_date, SavingsGoal.id)
    )
    if not include_archived:
        stmt = stmt.where(SavingsGoal.archived.is_(False))
    return [goal_out(g) for g in db.scalars(stmt).all()]


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(data: GoalCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    goal = SavingsGoal(
        user_id=user.id,
        name=data.name,
        target_amount=data.target_amount,
        currency=data.currency,
        target_date=data.target_date,
        archived=False,
    )
    if data.saved:
        goal.contributions.append(GoalContribution(amount=data.saved, date=local_today(), note="Уже было отложено"))
    db.add(goal)
    db.commit()
    return goal_out(_get_or_404(db, goal.id, user))


@router.patch("/{goal_id}", response_model=GoalOut)
def update_goal(goal_id: int, data: GoalUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    goal = _get_or_404(db, goal_id, user)
    changes = data.model_dump(exclude_unset=True)
    for field in ("name", "target_amount", "archived"):
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null")
    for key, value in changes.items():
        setattr(goal, key, value)
    db.commit()
    return goal_out(_get_or_404(db, goal_id, user))


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(goal_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.delete(_get_or_404(db, goal_id, user))
    db.commit()


@router.post("/{goal_id}/contributions", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def add_contribution(
    goal_id: int, data: ContributionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Put money aside for a goal (or take it out with a negative amount)."""
    goal = _get_or_404(db, goal_id, user)
    if data.amount == 0:
        raise HTTPException(422, "Amount must not be zero")
    saved = sum((c.amount for c in goal.contributions), Decimal(0))
    if saved + data.amount < 0:
        raise HTTPException(422, "Can't take back more than was saved")
    goal.contributions.append(GoalContribution(amount=data.amount, date=data.date or local_today(), note=data.note))
    db.commit()
    db.expire(goal)
    return goal_out(_get_or_404(db, goal_id, user))


@router.delete("/{goal_id}/contributions/{contribution_id}", response_model=GoalOut)
def delete_contribution(
    goal_id: int, contribution_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    goal = _get_or_404(db, goal_id, user)
    contribution = next((c for c in goal.contributions if c.id == contribution_id), None)
    if contribution is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contribution not found")
    goal.contributions.remove(contribution)
    db.commit()
    db.expire(goal)
    return goal_out(_get_or_404(db, goal_id, user))
