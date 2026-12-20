"""Accounts (card, cash, savings...) and transfers between them."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dates import today
from app.core.security import get_current_user
from app.models import Account, RecurringRule, Transaction, TransactionType, Transfer, User
from app.schemas import (
    AccountCreate,
    AccountOut,
    AccountsOverview,
    AccountUpdate,
    TransferCreate,
    TransferOut,
)
from app.services import rates
from app.services.money import base_amount, default_account, resolve_account

router = APIRouter(tags=["accounts"])


def balances(db: Session, user_id: int) -> dict[int, tuple[Decimal, int]]:
    """{account_id: (balance without initial_balance, number of operations)}."""
    result: dict[int, list] = {}
    rows = db.execute(
        select(
            Transaction.account_id,
            func.sum(case((Transaction.type == TransactionType.income, Transaction.amount), else_=-Transaction.amount)),
            func.count(Transaction.id),
        )
        .where(Transaction.user_id == user_id)
        .group_by(Transaction.account_id)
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
            .where(Transfer.user_id == user_id)
            .group_by(col_acc)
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
    """Accounts with balances. total_base: everything together in the main currency at today's ČNB rate."""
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
        active = db.scalar(
            select(func.count(Account.id)).where(
                Account.user_id == user.id, Account.archived.is_(False), Account.id != acc.id
            )
        )
        if not active:
            raise HTTPException(409, "You need at least one active account")
    for key, value in changes.items():
        setattr(acc, key, value)
    db.commit()
    base = user.base_currency or "CZK"
    return _out(acc, bal, _rate_map(db, [acc.currency, base]), base)


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Only an empty account can be deleted; an account with operations can be archived instead."""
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
    """A transfer between your own accounts: neither income nor expense.
    Between currencies, amount_to is what arrived; if omitted, the ČNB rate is used."""
    src = resolve_account(db, data.from_account_id, user)
    dst = resolve_account(db, data.to_account_id, user)
    if src.id == dst.id:
        raise HTTPException(422, "Choose two different accounts")
    day = data.date or today()
    amount = data.amount
    if data.currency and data.currency != src.currency:  # typed in another currency (the main one)
        amount = base_amount(db, amount, data.currency, day, src.currency)
        if amount <= 0:
            raise HTTPException(422, "The amount is too small for this account's currency")
    amount_to = data.amount_to
    if src.currency == dst.currency:
        amount_to = amount
    elif amount_to is None:
        amount_to = base_amount(db, amount, src.currency, day, dst.currency)
    t = Transfer(
        user_id=user.id,
        from_account_id=src.id,
        to_account_id=dst.id,
        amount_from=amount.quantize(Decimal("0.01")),
        amount_to=amount_to.quantize(Decimal("0.01")),
        date=day,
        description=data.description,
    )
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
    """ČNB exchange rates: how many crowns one unit of each currency costs on a date (today by default)."""
    result = {}
    for cur in rates.CURRENCIES:
        try:
            result[cur] = str(rates.rate(db, cur, on).normalize())
        except rates.RateUnavailable:
            result[cur] = None
    db.commit()
    return {"date": on or today(), "base": rates.BASE, "rates": result}
