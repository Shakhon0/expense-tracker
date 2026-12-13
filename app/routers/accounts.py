"""Accounts (card, cash, savings...) and transfers between them."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session, joinedload

from .. import rates
from ..timeutil import today
from ..auth import get_current_user
from ..database import get_db
from ..models import Account, RecurringRule, Transaction, TransactionType, Transfer, User
from ..schemas import (
    AccountCreate,
    AccountOut,
    AccountsOverview,
    AccountUpdate,
    TransferCreate,
    TransferOut,
)

router = APIRouter(tags=["accounts"])
DEFAULT_ACCOUNT_NAME = "Основной"


# ---------------------------------------------------------------- helpers used elsewhere

def default_account(db: Session, user_id: int) -> Account:
    """The account operations go to when none is chosen: the first active one.
    Creates «Основной» (CZK) for users who don't have any account yet."""
    acc = db.scalar(
        select(Account)
        .where(Account.user_id == user_id, Account.archived.is_(False))
        .order_by(Account.position, Account.id)
        .limit(1)
    )
    if acc is None:
        acc = db.scalar(select(Account).where(Account.user_id == user_id).order_by(Account.id).limit(1))
    if acc is None:
        acc = Account(user_id=user_id, name=DEFAULT_ACCOUNT_NAME, currency="CZK", kind="card",
                      initial_balance=Decimal(0), archived=False, position=0)
        db.add(acc)
        db.flush()
    return acc


def resolve_account(db: Session, account_id: int | None, user: User, keep: int | None = None) -> Account:
    """The account for a new operation. Archived accounts take nothing new
    (except `keep`: the account an edited operation already is on)."""
    if account_id is None:
        return default_account(db, user.id)
    acc = db.get(Account, account_id)
    if not acc or acc.user_id != user.id:
        raise HTTPException(422, "Account does not exist")
    if acc.archived and acc.id != keep:
        raise HTTPException(422, "Account is archived — restore it to add operations")
    return acc


def base_amount(db: Session, amount: Decimal, currency: str, on: date, base: str = "CZK") -> Decimal:
    """The amount in the user's main currency (`base`), by ČNB rates of that day."""
    try:
        return rates.convert(db, amount, currency, base, on)
    except rates.RateUnavailable:
        raise HTTPException(503, f"Exchange rate for {currency} is not available yet, try again later") from None


def recompute_base(db: Session, user: User) -> int:
    """After the main currency changes: recount every operation's amount_base.
    Returns how many could not be converted yet (no rate) — backfill finishes them later."""
    missing = 0
    txs = db.scalars(
        select(Transaction).options(joinedload(Transaction.account)).where(Transaction.user_id == user.id)
    ).all()
    for tx in txs:
        currency = tx.account.currency if tx.account else "CZK"
        try:
            tx.amount_base = rates.convert(db, tx.amount, currency, user.base_currency, tx.date)
        except rates.RateUnavailable:
            tx.amount_base = None
            missing += 1
    return missing


def fill_missing_base(db: Session, user: User, limit: int = 300) -> int:
    """Convert operations whose amount in the main currency is still unknown (the rate was
    unavailable when they were saved or when the main currency changed).
    Returns how many are still without it. Cheap when there are none."""
    base = user.base_currency or "CZK"
    txs = db.scalars(
        select(Transaction).options(joinedload(Transaction.account))
        .where(Transaction.user_id == user.id, Transaction.amount_base.is_(None)).limit(limit)
    ).all()
    if not txs:
        return 0
    left = 0
    for tx in txs:
        currency = tx.account.currency if tx.account else "CZK"
        try:
            tx.amount_base = rates.convert(db, tx.amount, currency, base, tx.date)
        except rates.RateUnavailable:
            left += 1
    db.commit()
    return left


def user_with_base(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> User:
    """Dependency for totals: first finish any conversions that are still missing."""
    fill_missing_base(db, user)
    return user


def backfill(db: Session) -> None:
    """Give every user an account and put old operations on it; fill missing CZK amounts.
    Runs at startup; cheap and safe to repeat."""
    user_ids = db.scalars(
        select(Transaction.user_id).where(Transaction.account_id.is_(None), Transaction.user_id.is_not(None)).distinct()
    ).all()
    rule_users = db.scalars(
        select(RecurringRule.user_id).where(RecurringRule.account_id.is_(None), RecurringRule.user_id.is_not(None)).distinct()
    ).all()
    for uid in set(user_ids) | set(rule_users):
        acc = default_account(db, uid)
        db.execute(update(Transaction).where(Transaction.user_id == uid, Transaction.account_id.is_(None))
                   .values(account_id=acc.id))
        db.execute(update(RecurringRule).where(RecurringRule.user_id == uid, RecurringRule.account_id.is_(None))
                   .values(account_id=acc.id))
    # Operations whose main-currency amount couldn't be computed (ČNB was unreachable at the time).
    missing = db.scalars(
        select(Transaction).options(joinedload(Transaction.account)).where(Transaction.amount_base.is_(None)).limit(5000)
    ).all()
    bases: dict[int | None, str] = {}
    for tx in missing:
        if tx.user_id not in bases:
            owner = db.get(User, tx.user_id) if tx.user_id else None
            bases[tx.user_id] = owner.base_currency if owner else "CZK"
        currency = tx.account.currency if tx.account else "CZK"
        try:
            tx.amount_base = rates.convert(db, tx.amount, currency, bases[tx.user_id], tx.date)
        except rates.RateUnavailable:
            pass
    db.commit()


def balances(db: Session, user_id: int) -> dict[int, tuple[Decimal, int]]:
    """{account_id: (balance without initial_balance, number of operations)}."""
    result: dict[int, list] = {}
    rows = db.execute(
        select(
            Transaction.account_id,
            func.sum(case((Transaction.type == TransactionType.income, Transaction.amount), else_=-Transaction.amount)),
            func.count(Transaction.id),
        ).where(Transaction.user_id == user_id).group_by(Transaction.account_id)
    ).all()
    for acc_id, total, count in rows:
        result.setdefault(acc_id, [Decimal(0), 0])
        result[acc_id][0] += Decimal(total or 0)
        result[acc_id][1] += count
    for col_acc, col_amount, sign in (
        (Transfer.from_account_id, Transfer.amount_from, -1),
        (Transfer.to_account_id, Transfer.amount_to, 1),
    ):
        for acc_id, total, count in db.execute(
            select(col_acc, func.sum(col_amount), func.count(Transfer.id))
            .where(Transfer.user_id == user_id).group_by(col_acc)
        ).all():
            result.setdefault(acc_id, [Decimal(0), 0])
            result[acc_id][0] += sign * Decimal(total or 0)
            result[acc_id][1] += count
    return {k: (v[0], v[1]) for k, v in result.items()}


def _out(acc: Account, bal: dict, rate_map: dict[str, Decimal | None], base: str = "CZK") -> AccountOut:
    moved, count = bal.get(acc.id, (Decimal(0), 0))
    out = AccountOut.model_validate(acc)
    out.balance = (Decimal(acc.initial_balance or 0) + moved).quantize(Decimal("0.01"))
    rate, base_rate = rate_map.get(acc.currency), rate_map.get(base)
    if acc.currency == base:
        out.balance_base = out.balance
    elif rate is not None and base_rate:
        out.balance_base = (out.balance * rate / base_rate).quantize(Decimal("0.01"))
    else:
        out.balance_base = None
    out.operations_count = count
    return out


def _rate_map(db: Session, currencies) -> dict[str, Decimal | None]:
    result = {}
    for cur in set(currencies) | {"CZK"}:
        try:
            result[cur] = rates.rate(db, cur)
        except rates.RateUnavailable:
            result[cur] = None
    return result


def _name_taken(db: Session, user: User, name: str, except_id: int | None = None) -> bool:
    # compared in Python: SQLite's lower() only knows Latin letters ("Основной" vs "основной")
    names = db.execute(select(Account.id, Account.name).where(Account.user_id == user.id)).all()
    return any(n.casefold() == name.casefold() and i != except_id for i, n in names)


def _get_or_404(db: Session, account_id: int, user: User) -> Account:
    acc = db.get(Account, account_id)
    if not acc or acc.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    return acc


# ---------------------------------------------------------------- accounts

@router.get("/accounts", response_model=AccountsOverview)
def list_accounts(
    include_archived: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Счета с остатками. total_base — всё вместе в основной валюте по сегодняшнему курсу ЧНБ."""
    default_account(db, user.id)
    stmt = select(Account).where(Account.user_id == user.id).order_by(Account.archived, Account.position, Account.id)
    if not include_archived:
        stmt = stmt.where(Account.archived.is_(False))
    accounts = db.scalars(stmt).all()
    base = user.base_currency or "CZK"
    rate_map = _rate_map(db, [a.currency for a in accounts] + [base])
    db.commit()  # keep downloaded rates
    bal = balances(db, user.id)
    out = [_out(a, bal, rate_map, base) for a in accounts]
    total = sum((o.balance_base for o in out if o.balance_base is not None and not o.archived), Decimal(0))
    return AccountsOverview(
        accounts=out,
        total_base=total.quantize(Decimal("0.01")),
        base_currency=base,
        rates={k: v for k, v in rate_map.items() if v is not None},
    )


@router.post("/accounts", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(data: AccountCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    default_account(db, user.id)  # so the first account a user adds isn't their only one by surprise
    if _name_taken(db, user, data.name):
        raise HTTPException(409, "Account with this name already exists")
    position = (db.scalar(select(func.max(Account.position)).where(Account.user_id == user.id)) or 0) + 1
    acc = Account(**data.model_dump(), user_id=user.id, archived=False, position=position)
    db.add(acc)
    db.commit()
    base = user.base_currency or "CZK"
    return _out(acc, {}, _rate_map(db, [acc.currency, base]), base)


@router.patch("/accounts/{account_id}", response_model=AccountOut)
def update_account(
    account_id: int, data: AccountUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    acc = _get_or_404(db, account_id, user)
    changes = data.model_dump(exclude_unset=True)
    for field in ("name", "currency", "kind", "initial_balance", "archived", "position"):
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null")
    if "name" in changes:
        if _name_taken(db, user, changes["name"], except_id=acc.id):
            raise HTTPException(409, "Account with this name already exists")
    bal = balances(db, user.id)
    if "currency" in changes and changes["currency"] != acc.currency and bal.get(acc.id, (0, 0))[1]:
        raise HTTPException(409, "Currency can't be changed for an account that has operations")
    if changes.get("archived"):
        active = db.scalar(select(func.count(Account.id)).where(
            Account.user_id == user.id, Account.archived.is_(False), Account.id != acc.id))
        if not active:
            raise HTTPException(409, "You need at least one active account")
    for key, value in changes.items():
        setattr(acc, key, value)
    db.commit()
    base = user.base_currency or "CZK"
    return _out(acc, bal, _rate_map(db, [acc.currency, base]), base)


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Удалить можно только пустой счёт. Счёт с операциями можно спрятать в архив."""
    acc = _get_or_404(db, account_id, user)
    if balances(db, user.id).get(acc.id, (0, 0))[1]:
        raise HTTPException(409, "Account has operations — archive it instead")
    others = db.scalar(select(func.count(Account.id)).where(Account.user_id == user.id, Account.id != acc.id))
    if not others:
        raise HTTPException(409, "You need at least one account")
    db.execute(update(RecurringRule).where(RecurringRule.account_id == acc.id).values(account_id=None))
    db.delete(acc)
    db.commit()


# ---------------------------------------------------------------- transfers

def _transfer_or_404(db: Session, transfer_id: int, user: User) -> Transfer:
    t = db.get(Transfer, transfer_id, options=[joinedload(Transfer.from_account), joinedload(Transfer.to_account)])
    if not t or t.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transfer not found")
    return t


@router.get("/transfers", response_model=list[TransferOut])
def list_transfers(
    date_from: date | None = None,
    date_to: date | None = None,
    account_id: int | None = None,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    filters = [Transfer.user_id == user.id]
    if date_from:
        filters.append(Transfer.date >= date_from)
    if date_to:
        filters.append(Transfer.date <= date_to)
    if account_id is not None:
        filters.append((Transfer.from_account_id == account_id) | (Transfer.to_account_id == account_id))
    return db.scalars(
        select(Transfer)
        .options(joinedload(Transfer.from_account), joinedload(Transfer.to_account))
        .where(*filters)
        .order_by(Transfer.date.desc(), Transfer.id.desc())
        .limit(limit)
    ).all()


@router.post("/transfers", response_model=TransferOut, status_code=status.HTTP_201_CREATED)
def create_transfer(data: TransferCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Перевод между своими счетами: не доход и не расход.
    Для счетов в разных валютах можно указать amount_to (сколько пришло), иначе — по курсу ЧНБ."""
    src = resolve_account(db, data.from_account_id, user)
    dst = resolve_account(db, data.to_account_id, user)
    if src.id == dst.id:
        raise HTTPException(422, "Choose two different accounts")
    day = data.date or today()
    amount_to = data.amount_to
    if src.currency == dst.currency:
        amount_to = data.amount
    elif amount_to is None:
        amount_to = base_amount(db, data.amount, src.currency, day, dst.currency)
    t = Transfer(user_id=user.id, from_account_id=src.id, to_account_id=dst.id,
                 amount_from=data.amount.quantize(Decimal("0.01")), amount_to=amount_to.quantize(Decimal("0.01")), date=day, description=data.description)
    db.add(t)
    db.commit()
    return _transfer_or_404(db, t.id, user)


@router.delete("/transfers/{transfer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transfer(transfer_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.delete(_transfer_or_404(db, transfer_id, user))
    db.commit()


# ---------------------------------------------------------------- rates

@router.get("/rates", tags=["rates"])
def get_rates(on: date | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Курсы ЧНБ: сколько крон стоит 1 единица валюты на дату (по умолчанию сегодня)."""
    result = {}
    for cur in rates.CURRENCIES:
        try:
            result[cur] = str(rates.rate(db, cur, on).normalize())
        except rates.RateUnavailable:
            result[cur] = None
    db.commit()
    return {"date": on or today(), "base": rates.BASE, "rates": result}
