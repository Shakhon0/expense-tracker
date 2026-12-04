from datetime import date as Date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from .models import TransactionType


# ---------- Categories ----------
class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    type: TransactionType


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=50)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    type: TransactionType


# ---------- Transactions ----------
class TransactionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    type: TransactionType
    date: Date
    description: str | None = Field(default=None, max_length=255)
    category_id: int | None = None


class TransactionUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    type: TransactionType | None = None
    date: Date | None = None
    description: str | None = Field(default=None, max_length=255)
    category_id: int | None = None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    amount: Decimal
    type: TransactionType
    date: Date
    description: str | None
    category: CategoryOut | None


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    limit: int
    offset: int


# ---------- Stats ----------
class Balance(BaseModel):
    income: Decimal
    expense: Decimal
    balance: Decimal


class CategoryStat(BaseModel):
    category_id: int | None
    category_name: str
    total: Decimal
    count: int
    percent: float


class MonthlyStats(BaseModel):
    year: int
    month: int
    income: Decimal
    expense: Decimal
    balance: Decimal
    transactions_count: int
    expenses_by_category: list[CategoryStat]
    income_by_category: list[CategoryStat]
    daily_avg_expense: Decimal


class MonthTrend(BaseModel):
    month: str
    income: Decimal
    expense: Decimal
    balance: Decimal


# ---------- Budgets ----------
class BudgetSet(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class BudgetStatus(BaseModel):
    category_id: int
    category_name: str
    limit: Decimal
    spent: Decimal
    remaining: Decimal
    percent: float
    status: str  # "ok" | "warning" (>= 80%) | "over"


# ---------- Recurring ----------
class RecurringCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    type: TransactionType
    category_id: int | None = None
    description: str | None = Field(default=None, max_length=255)
    day_of_month: int = Field(ge=1, le=31)
    start_date: Date | None = None  # default: today


class RecurringUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    category_id: int | None = None
    description: str | None = Field(default=None, max_length=255)
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    active: bool | None = None


class RecurringOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    amount: Decimal
    type: TransactionType
    category: CategoryOut | None
    description: str | None
    day_of_month: int
    start_date: Date
    active: bool
    next_date: Date | None = None


class RecurringApplyResult(BaseModel):
    created: int


class DayStat(BaseModel):
    date: Date
    income: Decimal
    expense: Decimal
    count: int


class QuickSuggestion(BaseModel):
    """A frequent operation the user can repeat in one tap."""
    type: TransactionType
    category: CategoryOut | None
    description: str | None
    amount: Decimal        # amount used the last time
    count: int             # how often it happened in the period
