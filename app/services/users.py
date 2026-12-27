"""Removing a person's account with everything that belongs to it."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Account,
    ApiKey,
    AssistantUsage,
    Budget,
    BudgetAlert,
    Category,
    GoalContribution,
    PasswordReset,
    PushSubscription,
    RecurringRule,
    RecurringRun,
    SavingsGoal,
    Transaction,
    Transfer,
    User,
)


def delete_user(db: Session, uid: int) -> None:
    """Delete the user and all their data. The caller commits."""
    goal_ids = select(SavingsGoal.id).where(SavingsGoal.user_id == uid)
    rule_ids = select(RecurringRule.id).where(RecurringRule.user_id == uid)
    budget_ids = select(Budget.id).where(Budget.user_id == uid)
    # Explicit order instead of relying on ON DELETE CASCADE: SQLite only enforces
    # foreign keys when asked to, and this must work the same everywhere.
    db.execute(delete(GoalContribution).where(GoalContribution.goal_id.in_(goal_ids)))
    db.execute(delete(RecurringRun).where(RecurringRun.rule_id.in_(rule_ids)))
    db.execute(delete(BudgetAlert).where(BudgetAlert.budget_id.in_(budget_ids)))
    for model in (
        Transaction,
        Transfer,
        RecurringRule,
        Budget,
        SavingsGoal,
        Account,
        Category,
        ApiKey,
        PasswordReset,
        PushSubscription,
        AssistantUsage,
    ):
        db.execute(delete(model).where(model.user_id == uid))
    db.execute(delete(User).where(User.id == uid))
