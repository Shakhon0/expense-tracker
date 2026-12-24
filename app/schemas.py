"""Request and response shapes of the API (validated by Pydantic, shown in /docs)."""

from datetime import date as Date
from datetime import datetime as DateTime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.dates import check_year
from app.models import TransactionType


# ---------- Categories ----------
class CategoryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=50)
    type: TransactionType


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=50)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    type: TransactionType


# A date people enter: must be a real year (1990–2100), not a typo.
Day = Annotated[Date, AfterValidator(check_year)]


# ---------- Accounts ----------
Currency = Literal[
    "CZK", "EUR", "USD", "GBP", "CHF", "PLN", "HUF", "TRY", "CNY", "JPY", "KRW", "KZT", "UAH", "UZS", "KGS", "GEL"
]  # keep in step with rates.CURRENCIES
AccountKind = Literal["card", "cash", "savings", "other"]


class AccountRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    currency: str
    kind: str


class AccountCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=50)
    currency: Currency = "CZK"
    kind: AccountKind = "card"
    initial_balance: Decimal = Field(default=Decimal(0), max_digits=14, decimal_places=2)
    wallet_card: str | None = Field(default=None, max_length=80)


class AccountUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=50)
    currency: Currency | None = None
    kind: AccountKind | None = None
    initial_balance: Decimal | None = Field(default=None, max_digits=14, decimal_places=2)
    wallet_card: str | None = Field(default=None, max_length=80)
    archived: bool | None = None
    position: int | None = None


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    currency: str
    kind: str
    initial_balance: Decimal
    wallet_card: str | None
    archived: bool
    position: int
    balance: Decimal = Decimal(0)  # in the account's currency
    balance_base: Decimal | None = None  # in the main currency at today's ČNB rate (None if no rate yet)
    operations_count: int = 0


class AccountsOverview(BaseModel):
    accounts: list[AccountOut]
    total_base: Decimal  # everything together, in the main currency
    base_currency: str = "CZK"  # the user's main currency
    rates: dict[str, Decimal]  # CZK for 1 unit (ČNB), used for the conversion


class TransferCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    from_account_id: int
    to_account_id: int
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2, description="Amount taken from the source account")
    amount_to: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=12,
        decimal_places=2,
        description="Amount received (different currencies; if omitted, converted at the ČNB rate)",
    )
    date: Day | None = None
    description: str | None = Field(default=None, max_length=255)
    currency: Currency | None = Field(
        default=None, description="Currency `amount` was typed in; converted to the account's. Default: the account's"
    )


class TransferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    from_account: AccountRef
    to_account: AccountRef
    amount_from: Decimal
    amount_to: Decimal
    date: Date
    description: str | None


# ---------- Transactions ----------
class TransactionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    type: TransactionType
    date: Day
    description: str | None = Field(default=None, max_length=255)
    category_id: int | None = None
    account_id: int | None = Field(default=None, description="If omitted, the main account")
    currency: Currency | None = Field(
        default=None, description="Currency `amount` was typed in; converted to the account's. Default: the account's"
    )


class TransactionUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    type: TransactionType | None = None
    date: Day | None = None
    description: str | None = Field(default=None, max_length=255)
    category_id: int | None = None
    account_id: int | None = None
    currency: Currency | None = Field(
        default=None, description="Currency `amount` was typed in; converted to the account's. Default: the account's"
    )


class PhraseIn(BaseModel):
    text: str = Field(min_length=1, max_length=300, description="A phrase like «кофе в Старбаксе 150 крон вчера»")


class PhraseDraft(BaseModel):
    """A draft operation read from a phrase. Nothing is saved: the app shows it for confirmation."""

    understood: bool = Field(description="True when an amount was found")
    type: TransactionType
    amount: Decimal | None = None
    currency: Currency = Field(description="Said in the phrase, otherwise the main currency")
    date: Date
    description: str | None = None
    category_id: int | None = None
    category_name: str | None = None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    amount: Decimal
    type: TransactionType
    date: Date
    description: str | None
    category: CategoryOut | None
    account: AccountRef | None = None
    amount_base: Decimal | None = None  # in the user's main currency
    source: str | None = None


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
    not_converted: int = 0  # operations left out of the totals: no ČNB rate yet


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
    limit: Decimal  # in the user's main currency (converted at today's ČNB rate)
    limit_original: Decimal  # the number as it was typed …
    limit_currency: str  # … and its currency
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
    start_date: Day | None = None  # default: today
    account_id: int | None = None
    currency: Currency | None = Field(
        default=None, description="Currency `amount` was typed in; converted to the account's. Default: the account's"
    )


class RecurringUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    category_id: int | None = None
    description: str | None = Field(default=None, max_length=255)
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    active: bool | None = None
    account_id: int | None = None
    currency: Currency | None = Field(
        default=None, description="Currency `amount` was typed in; converted to the account's. Default: the account's"
    )


class RecurringOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    amount: Decimal
    type: TransactionType
    category: CategoryOut | None
    account: AccountRef | None = None
    description: str | None
    day_of_month: int
    start_date: Date
    active: bool
    next_date: Date | None = None
    amount_base: Decimal | None = None  # in the user's main currency (list only), for monthly totals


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
    amount: Decimal  # amount used the last time
    count: int  # how often it happened in the period
    account: AccountRef | None = None


# ---------- Savings goals ----------
class GoalCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)
    target_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: Currency = "CZK"
    target_date: Day | None = None
    saved: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2, description="Amount already saved (optional)"
    )


class GoalUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    target_amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    target_date: Day | None = None
    archived: bool | None = None


class ContributionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    amount: Decimal = Field(
        max_digits=12, decimal_places=2, description="A negative amount takes money out of the goal"
    )
    date: Day | None = None
    note: str | None = Field(default=None, max_length=255)


class ContributionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    amount: Decimal
    date: Date
    note: str | None


class GoalOut(BaseModel):
    id: int
    name: str
    target_amount: Decimal
    currency: str
    target_date: Date | None
    archived: bool
    saved: Decimal
    remaining: Decimal
    percent: float
    reached: bool
    months_left: int | None  # full months until target_date
    monthly_needed: Decimal | None  # how much to put aside per month to make it in time
    contributions: list[ContributionOut] = []


# ---------- Automations (Apple Pay / Android) ----------
class ApiKeyCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(default="iPhone", min_length=1, max_length=50)


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    prefix: str
    created_at: DateTime
    last_used_at: DateTime | None


class ApiKeyCreated(ApiKeyOut):
    key: str  # shown once


class PaymentHook(BaseModel):
    """What Shortcuts (Apple Pay) or an Android automation sends after a payment."""

    model_config = ConfigDict(str_strip_whitespace=True)
    amount: str | float | None = Field(default=None, description="«149,90 Kč», «€12.50», 149.9 …")
    merchant: str | None = Field(default=None, max_length=255)
    card: str | None = Field(default=None, max_length=255, description="Card name in Apple Wallet")
    currency: str | None = Field(default=None, max_length=8)
    type: TransactionType = TransactionType.expense
    date: Day | None = None
    text: str | None = Field(default=None, max_length=1000, description="Notification text (Android)")
    source: str | None = Field(default=None, max_length=20)


class PaymentHookResult(BaseModel):
    status: str  # "created" | "duplicate"
    transaction: TransactionOut


class SayHook(BaseModel):
    text: str = Field(default="", max_length=300, description="The phrase, e.g. «coffee at Starbucks 150 crowns»")
    lang: str | None = Field(default=None, max_length=5, description="For errors before the user is known")


class SayHookResult(BaseModel):
    status: str  # "created" | "not_understood" | "error"
    message: str  # ready to show or speak, in the user's language
    transaction_id: int | None = None


# ---------------------------------------------------------------- assistant


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class AskIn(BaseModel):
    messages: list[ChatMessage] = Field(
        min_length=1, max_length=40, description="The conversation so far, oldest first; the last one is the question"
    )


class AskOut(BaseModel):
    answer: str
    left_today: int


class AssistantStatus(BaseModel):
    enabled: bool
    daily_limit: int
    left_today: int
