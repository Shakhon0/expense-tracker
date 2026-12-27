"""Database tables (SQLAlchemy ORM). Every row that holds a person's data has a user_id,
and every query filters by it, so users never see each other's data."""

import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class TransactionType(str, enum.Enum):
    income = "income"
    expense = "expense"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # Login tokens issued before this moment stop working (set when the password changes).
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime)
    # Main currency: totals, budgets and charts are shown in it (CZK, KZT, EUR, USD).
    base_currency: Mapped[str] = mapped_column(String(3), default="CZK", server_default="CZK")
    # Interface language (ru, en, cs, zh, es, hi, fr, ar, pt): exports, import errors and notifications use it.
    lang: Mapped[str] = mapped_column(String(5), default="ru", server_default="ru")


def _owner():
    """Every user-owned table gets the same user_id column."""
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True)


class Category(Base):
    __tablename__ = "categories"
    # Category names are unique per user (two users can both have "Еда").
    __table_args__ = (UniqueConstraint("user_id", "name", "type", name="uq_category_user_name_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = _owner()
    name: Mapped[str] = mapped_column(String(50))
    type: Mapped[TransactionType] = mapped_column(Enum(TransactionType))

    transactions: Mapped[list["Transaction"]] = relationship(back_populates="category")


class Account(Base):
    """Where money lives: a bank card, cash, a savings account... Each has its own currency."""

    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_account_user_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = _owner()
    name: Mapped[str] = mapped_column(String(50))
    currency: Mapped[str] = mapped_column(String(3), default="CZK")
    kind: Mapped[str] = mapped_column(String(20), default="card")  # card | cash | savings | other
    initial_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal(0))
    # Name of the card in Apple Wallet / Google Wallet, to file automatic payments here.
    wallet_card: Mapped[str | None] = mapped_column(String(80))
    archived: Mapped[bool] = mapped_column(default=False)
    position: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = _owner()
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    type: Mapped[TransactionType] = mapped_column(Enum(TransactionType), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str | None] = mapped_column(String(255))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"), index=True)
    # The amount in the user's main currency (ČNB rates on the operation's date).
    # Totals, charts and budgets use this.
    amount_base: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    # "apple_pay", "android", "import"... None = entered by hand.
    source: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    category: Mapped[Category | None] = relationship(back_populates="transactions")
    account: Mapped[Account | None] = relationship()


class Budget(Base):
    """Monthly spending limit for one expense category."""

    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = _owner()
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # the currency the limit was typed in; shown in the user's main currency at today's rate
    currency: Mapped[str] = mapped_column(String(3), default="CZK", server_default="CZK")

    category: Mapped[Category] = relationship()


class RecurringRule(Base):
    """A payment that repeats every month (rent, phone, salary...)."""

    __tablename__ = "recurring_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = _owner()
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    type: Mapped[TransactionType] = mapped_column(Enum(TransactionType))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    description: Mapped[str | None] = mapped_column(String(255))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    day_of_month: Mapped[int]  # 1..31, clamped to month length (31 -> 28 in February)
    start_date: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(default=True)

    category: Mapped[Category | None] = relationship()
    account: Mapped[Account | None] = relationship()


class RecurringRun(Base):
    """Remembers which months a rule has already created a transaction for."""

    __tablename__ = "recurring_runs"
    __table_args__ = (UniqueConstraint("rule_id", "period", name="uq_run_rule_period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("recurring_rules.id", ondelete="CASCADE"))
    period: Mapped[str] = mapped_column(String(7))  # "YYYY-MM"
    transaction_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id", ondelete="SET NULL"))


class PasswordReset(Base):
    """One-time "forgot password" link. Only a hash of the token is stored."""

    __tablename__ = "password_resets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ExchangeRate(Base):
    """ČNB rate: CZK for 1 unit of `currency`, as declared on `date`."""

    __tablename__ = "exchange_rates"

    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 6))


class Transfer(Base):
    """Money moved between two of the user's accounts. Not income, not expense.

    amount_to can differ from amount_from when the accounts have different currencies."""

    __tablename__ = "transfers"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = _owner()
    from_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    to_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    amount_from: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    amount_to: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    date: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    from_account: Mapped[Account] = relationship(foreign_keys=[from_account_id])
    to_account: Mapped[Account] = relationship(foreign_keys=[to_account_id])


class SavingsGoal(Base):
    """ "Save 30 000 Kč for a laptop by May." Progress = sum of contributions."""

    __tablename__ = "savings_goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = _owner()
    name: Mapped[str] = mapped_column(String(80))
    target_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), default="CZK")
    target_date: Mapped[date | None] = mapped_column(Date)
    archived: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    contributions: Mapped[list["GoalContribution"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="GoalContribution.date"
    )


class GoalContribution(Base):
    """Money put aside for a goal (negative = taken back)."""

    __tablename__ = "goal_contributions"

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("savings_goals.id", ondelete="CASCADE"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    date: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    goal: Mapped[SavingsGoal] = relationship(back_populates="contributions")


class ApiKey(Base):
    """Personal key for automations (Apple Pay via Shortcuts, Android apps). Only a hash is stored."""

    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    prefix: Mapped[str] = mapped_column(String(12))  # first characters, to recognise the key in the list
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime)


class PushSubscription(Base):
    """A browser/phone that agreed to get notifications (Web Push). Holds no personal data,
    only the push service's address for this device and its encryption keys."""

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BudgetAlert(Base):
    """A budget notification already sent: each level (80 %, 100 %) once per budget per month."""

    __tablename__ = "budget_alerts"
    __table_args__ = (UniqueConstraint("budget_id", "period", "level", name="uq_budget_alert"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("budgets.id", ondelete="CASCADE"), index=True)
    period: Mapped[str] = mapped_column(String(7))  # "2026-12"
    level: Mapped[int] = mapped_column()  # 80 or 100
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AppSecret(Base):
    """Server-wide generated secrets that must survive redeploys (the Web Push signing key)."""

    __tablename__ = "app_secrets"

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class AssistantUsage(Base):
    """How many questions a user asked the assistant on a day, for the daily limit.
    Only the count is kept: the questions and answers themselves are never stored."""

    __tablename__ = "assistant_usage"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_assistant_usage"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column(default=0)
