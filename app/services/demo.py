"""The demo: a visitor looks around without signing up.

Each visitor gets a separate throwaway account filled with made-up data, so nobody sees or spoils
anybody else's. It has no password, its login token lives for a day, and after that the account
is deleted with everything in it (`remove_expired`, called at startup and before each new demo).
"""

import calendar
import json
import secrets
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models import (
    Account,
    Budget,
    Category,
    GoalContribution,
    RecurringRule,
    SavingsGoal,
    Transaction,
    TransactionType,
    Transfer,
    User,
)
from app.services.users import delete_user

DOMAIN = "@demo.invalid"  # .invalid can never be a real address (RFC 2606)
TTL = timedelta(hours=24)
# The account outlives its token by an hour: a token must never point to an id that is free again.
KEEP = TTL + timedelta(hours=1)
MAX_ACTIVE = 300  # demo accounts at the same time, so a script can't fill the database

I18N = Path(__file__).resolve().parents[1] / "static" / "i18n"

FOOD, HOME, TRANSPORT, PHONE, FUN, CLOTHES, HEALTH, STUDY = range(8)
EXPENSE_CATS = (
    "Еда и продукты",
    "Жильё",
    "Транспорт",
    "Связь и интернет",
    "Развлечения",
    "Одежда",
    "Здоровье",
    "Учёба",
)
INCOME_CATS = ("Зарплата", "Подработка")

# (day, amount, category, note, paid in cash). Notes are names of places, the same in every language.
MONTH = (
    (1, 9500, HOME, None, False),
    (1, 189, FOOD, "Billa", False),
    (2, 550, TRANSPORT, "PID Lítačka", False),
    (3, 742, FOOD, "Lidl", False),
    (4, 85, FOOD, "Starbucks", False),
    (5, 399, PHONE, "Vodafone", False),
    (6, 219, FUN, "Cinema City", False),
    (8, 618, FOOD, "Albert", False),
    (9, 169, FUN, "Spotify", False),
    (11, 145, FOOD, "Bageterie Boulevard", True),
    (12, 243, HEALTH, "Dr. Max", False),
    (13, 129, TRANSPORT, "Bolt", False),
    (15, 836, FOOD, "Lidl", False),
    (17, 239, FUN, "Netflix", False),
    (18, 690, STUDY, "Coursera", False),
    (19, 95, FOOD, "Starbucks", True),
    (20, 457, FOOD, "Albert", False),
    (22, 1290, CLOTHES, "Zara", False),
    (23, 320, FUN, "Bowling", True),
    (24, 164, FOOD, "KFC", False),
    (25, 912, FOOD, "Kaufland", False),
    (27, 149, TRANSPORT, "Bolt", False),
    (28, 271, FOOD, "Billa", False),
)
SALARY, SIDE_JOB = 28500, 4200
# past months differ a little, so the chart is not flat: percent of the amounts above, newest first
VARIATION = (100, 93, 108, 97, 115, 89)


@lru_cache
def _words(lang: str) -> dict[str, str]:
    """The page's own translations: demo categories are named like those of a new account."""
    if lang == "ru":
        return {}
    text = (I18N / f"{lang}.js").read_text(encoding="utf-8")
    start = "window.I18N_DICT = "
    return json.loads(text[text.index(start) + len(start) :].rstrip().rstrip(";"))


def is_demo(user: User) -> bool:
    return user.email.endswith(DOMAIN)


def _month_back(today: date, back: int) -> tuple[int, int]:
    n = today.year * 12 + today.month - 1 - back
    return n // 12, n % 12 + 1


def create(db: Session, lang: str, today: date) -> User:
    """A new demo account with half a year of made-up records up to `today`. The caller commits."""

    def t(russian: str) -> str:
        return _words(lang).get(russian, russian)

    user = User(
        email=f"demo-{secrets.token_hex(8)}{DOMAIN}",
        password_hash="!",  # nosec B106 - not a password: no password matches it, so nobody can log in with one
        lang=lang,
        base_currency="CZK",
        created_at=utcnow(),
    )
    db.add(user)
    db.flush()

    card = Account(user_id=user.id, name="Fio", currency="CZK", kind="card", initial_balance=18000, position=0)
    cash = Account(user_id=user.id, name=t("Наличные"), currency="CZK", kind="cash", initial_balance=600, position=1)
    euro = Account(
        user_id=user.id, name=t("Сбережения"), currency="EUR", kind="savings", initial_balance=1200, position=2
    )
    spend = [Category(user_id=user.id, name=t(n), type=TransactionType.expense) for n in EXPENSE_CATS]
    earn = [Category(user_id=user.id, name=t(n), type=TransactionType.income) for n in INCOME_CATS]
    db.add_all([card, cash, euro, *spend, *earn])
    db.flush()

    def record(day: date, amount: Decimal, kind: TransactionType, cat: Category, note=None, account=card):
        if day <= today:
            db.add(
                Transaction(
                    user_id=user.id,
                    amount=amount,
                    amount_base=amount,  # crowns on a crown account: no exchange rate needed
                    type=kind,
                    date=day,
                    description=note,
                    category_id=cat.id,
                    account_id=account.id,
                )
            )

    for back, percent in enumerate(VARIATION):
        year, month = _month_back(today, back)
        record(date(year, month, 1), Decimal(SALARY), TransactionType.income, earn[0])
        record(date(year, month, 16), Decimal(SIDE_JOB * percent // 100), TransactionType.income, earn[1])
        for day, amount, cat, note, in_cash in MONTH:
            same = cat in (HOME, PHONE) or note in ("PID Lítačka", "Spotify", "Netflix")  # fixed prices
            value = Decimal(amount if same else amount * percent // 100)
            record(date(year, month, day), value, TransactionType.expense, spend[cat], note, cash if in_cash else card)
        withdrawn = date(year, month, 10)
        if withdrawn <= today:
            db.add(
                Transfer(
                    user_id=user.id,
                    from_account_id=card.id,
                    to_account_id=cash.id,
                    amount_from=600,
                    amount_to=600,
                    date=withdrawn,
                )
            )

    for cat, limit in ((FOOD, 5000), (FUN, 1500), (CLOTHES, 1200)):
        db.add(Budget(user_id=user.id, category_id=spend[cat].id, amount=limit, currency="CZK"))
    tomorrow = today + timedelta(days=1)  # this month's payments are already among the records
    for day, amount, cat, note in ((1, 9500, HOME, None), (9, 169, FUN, "Spotify"), (17, 239, FUN, "Netflix")):
        db.add(
            RecurringRule(
                user_id=user.id,
                amount=amount,
                type=TransactionType.expense,
                category_id=spend[cat].id,
                description=note,
                account_id=card.id,
                day_of_month=day,
                start_date=tomorrow,
            )
        )
    year, month = _month_back(today, -5)
    goal = SavingsGoal(
        user_id=user.id,
        name="MacBook Air",
        target_amount=30000,
        currency="CZK",
        target_date=date(year, month, calendar.monthrange(year, month)[1]),
    )
    db.add(goal)
    db.flush()
    for back in (3, 2, 1):
        db.add(GoalContribution(goal_id=goal.id, amount=4000, date=date(*_month_back(today, back), 2)))
    return user


def active(db: Session) -> int:
    return db.scalar(select(func.count(User.id)).where(User.email.endswith(DOMAIN)))


def remove_expired(db: Session) -> int:
    """Delete demo accounts whose day is over."""
    old = db.scalars(select(User.id).where(User.email.endswith(DOMAIN), User.created_at < utcnow() - KEEP)).all()
    for uid in old:
        delete_user(db, uid)
    db.commit()
    return len(old)
