"""Export transactions to CSV / Excel and import them back from CSV.

CSV format (the same one export produces, so a file can be exported and re-imported):

    date,type,amount,currency,account,category,description,amount_czk
    2026-12-01,expense,250.00,CZK,Основной,Еда,Обед,250.00

Import is forgiving, so files from Excel or a bank also work:
  * delimiter "," or ";" (or tab), optional UTF-8 BOM;
  * headers in English or Russian (Дата, Тип, Сумма, Категория, Описание/Комментарий);
  * dates as 2026-12-01, 01.12.2026 or 01/12/2026;
  * amounts like "1 250,50", "1250.50 Kč" or "-250" (a minus means expense when there is no type column);
  * unknown categories are created; rows identical to an existing operation are skipped as duplicates;
  * an "account" column puts rows on that account (by name), otherwise on the main account.
"""

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import Account, Category, Transaction, TransactionType, User
from app.services import rates
from app.services.money import base_amount, default_account
from app.services.texts import all_words, tr

router = APIRouter(tags=["import / export"])

MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 5000


def _transactions(
    db: Session, user: User, date_from, date_to, type_, category_id, account_id=None
) -> list[Transaction]:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must be <= date_to")
    filters = [Transaction.user_id == user.id]
    if date_from:
        filters.append(Transaction.date >= date_from)
    if date_to:
        filters.append(Transaction.date <= date_to)
    if type_:
        filters.append(Transaction.type == type_)
    if category_id is not None:
        filters.append(Transaction.category_id == category_id)
    if account_id is not None:
        filters.append(Transaction.account_id == account_id)
    stmt = (
        select(Transaction)
        .options(joinedload(Transaction.category), joinedload(Transaction.account))
        .where(*filters)
        .order_by(Transaction.date, Transaction.id)
    )
    return list(db.scalars(stmt).all())


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_text(value: str | None) -> str:
    """Text that a spreadsheet must not run as a formula.

    A comment like =HYPERLINK("http://evil", "click") — from a bank statement or a shop name —
    would otherwise become a live formula when the file is opened in Excel/Sheets."""
    value = value or ""
    return "'" + value if value.startswith(FORMULA_START) else value


def _filename(ext: str, date_from: date | None, date_to: date | None) -> str:
    if date_from and date_to:
        part = f"{date_from:%Y-%m-%d}_{date_to:%Y-%m-%d}"
    elif date_from:
        part = f"from_{date_from:%Y-%m-%d}"
    elif date_to:
        part = f"to_{date_to:%Y-%m-%d}"
    else:
        part = "all"
    return f"moi-dengi_{part}.{ext}"


def _download(content: bytes, media_type: str, filename: str) -> Response:
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/transactions.csv")
def export_csv(
    date_from: date | None = None,
    date_to: date | None = None,
    type: TransactionType | None = None,
    category_id: int | None = None,
    account_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """CSV: comma-separated, dot as the decimal separator, UTF-8 with BOM (so Excel shows Cyrillic)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    base = user.base_currency or "CZK"
    w.writerow(
        ["date", "type", "amount", "currency", "account", "category", "description", "amount_main", "main_currency"]
    )
    for tx in _transactions(db, user, date_from, date_to, type, category_id, account_id):
        w.writerow(
            [
                tx.date.isoformat(),
                tx.type.value,
                f"{tx.amount:.2f}",
                tx.account.currency if tx.account else "CZK",
                safe_text(tx.account.name if tx.account else ""),
                safe_text(tx.category.name if tx.category else ""),
                safe_text(tx.description),
                f"{(tx.amount_base if tx.amount_base is not None else tx.amount):.2f}",
                base,
            ]
        )
    return _download(
        ("﻿" + buf.getvalue()).encode("utf-8"),
        "text/csv; charset=utf-8",
        _filename("csv", date_from, date_to),
    )


@router.get("/export/transactions.xlsx")
def export_xlsx(
    date_from: date | None = None,
    date_to: date | None = None,
    type: TransactionType | None = None,
    category_id: int | None = None,
    account_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Excel workbook: «Операции» (one row per operation) and «Итоги» (totals per category),
    with sheet names, headers and words in the user's interface language."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    rows = _transactions(db, user, date_from, date_to, type, category_id, account_id)
    lang = user.lang
    kind_name = {t: tr(lang, t.value) for t in TransactionType}
    no_cat = tr(lang, "no_category")
    ops_title = tr(lang, "sheet_ops")
    ops = "'" + ops_title.replace("'", "''") + "'"  # sheet name as used inside formulas
    money = "#,##0.00"
    base = user.base_currency or "CZK"
    symbol = rates.CURRENCY_SYMBOLS.get(base, base)
    czk = f'#,##0.00 "{symbol}"'
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="2E3A9E")

    wb = Workbook()
    ws = wb.active
    ws.title = ops_title
    ws.append(
        [
            tr(lang, "col_date"),
            tr(lang, "col_type"),
            tr(lang, "col_amount"),
            tr(lang, "col_currency"),
            tr(lang, "col_account"),
            tr(lang, "col_category"),
            tr(lang, "col_description"),
            tr(lang, "col_amount_in", symbol),
        ]
    )
    for tx in rows:
        sign = 1 if tx.type == TransactionType.income else -1
        base = tx.amount_base if tx.amount_base is not None else tx.amount
        ws.append(
            [
                tx.date,
                kind_name[tx.type],
                float(sign * tx.amount),
                tx.account.currency if tx.account else "CZK",
                tx.account.name if tx.account else "",
                tx.category.name if tx.category else no_cat,
                tx.description or "",
                float(sign * base),
            ]
        )
    # text columns (account, category, description) stay text, never formulas
    for row in ws.iter_rows(min_row=2, min_col=5, max_col=7):
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    for cell in ws[1]:
        cell.font, cell.fill = head_font, head_fill
        cell.alignment = Alignment(vertical="center")
    for r in range(2, ws.max_row + 1):
        ws.cell(r, 1).number_format = "DD.MM.YYYY"
        ws.cell(r, 3).number_format = money
        ws.cell(r, 8).number_format = czk
    last = ws.max_row
    if rows:
        ws.append([])
        ws.append([tr(lang, "total_in", symbol)] + [None] * 6 + [f"=SUM(H2:H{last})"])
        total_row = ws.max_row
        ws.cell(total_row, 1).font = Font(bold=True)
        ws.cell(total_row, 8).font = Font(bold=True)
        ws.cell(total_row, 8).number_format = czk
        ws.auto_filter.ref = f"A1:H{last}"
    for col, width in zip("ABCDEFGH", (12, 10, 13, 8, 16, 22, 36, 15), strict=True):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"

    # Totals per category in CZK, as formulas over the first sheet so they update if the user edits it.
    ss = wb.create_sheet(tr(lang, "sheet_totals"))
    ss.append([tr(lang, "col_category"), tr(lang, "col_type"), tr(lang, "col_sum_in", symbol), tr(lang, "col_count")])
    seen: list[tuple[str, str]] = []
    for tx in rows:
        key = (tx.category.name if tx.category else no_cat, kind_name[tx.type])
        if key not in seen:
            seen.append(key)
    seen.sort(key=lambda k: (k[1] != kind_name[TransactionType.expense], k[0].lower()))
    for name, kind in seen:
        r = ss.max_row + 1
        ss.append(
            [
                name,
                kind,
                f"=ABS(SUMIFS({ops}!$H$2:$H${last},{ops}!$F$2:$F${last},A{r},{ops}!$B$2:$B${last},B{r}))",
                f"=COUNTIFS({ops}!$F$2:$F${last},A{r},{ops}!$B$2:$B${last},B{r})",
            ]
        )
        ss.cell(r, 1).data_type = "s"
        ss.cell(r, 3).number_format = czk
    for cell in ss[1]:
        cell.font, cell.fill = head_font, head_fill
    for col, width in zip("ABCD", (24, 10, 16, 11), strict=True):
        ss.column_dimensions[col].width = width
    ss.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return _download(
        buf.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        _filename("xlsx", date_from, date_to),
    )


# ---------------------------------------------------------------- import

HEADER_ALIASES = {
    "date": {"date", "дата", "datum", "день"},
    "type": {"type", "тип", "вид", "typ"},
    "amount": {"amount", "сумма", "částka", "castka", "sum", "summa"},
    "category": {"category", "категория", "kategorie"},
    "description": {"description", "описание", "комментарий", "comment", "note", "заметка", "popis"},
    "account": {"account", "счёт", "счет", "účet", "ucet"},
}
# our own Excel headers in every interface language (an export saved as CSV imports back)
for _field, _key in (
    ("date", "col_date"),
    ("type", "col_type"),
    ("amount", "col_amount"),
    ("category", "col_category"),
    ("description", "col_description"),
    ("account", "col_account"),
):
    HEADER_ALIASES[_field] |= all_words(_key)
TYPE_WORDS = {
    "income": TransactionType.income,
    "доход": TransactionType.income,
    "приход": TransactionType.income,
    "příjem": TransactionType.income,
    "+": TransactionType.income,
    "expense": TransactionType.expense,
    "расход": TransactionType.expense,
    "трата": TransactionType.expense,
    "výdaj": TransactionType.expense,
    "-": TransactionType.expense,
    # the words our own Excel export writes, in every interface language
    **{w: TransactionType.income for w in all_words("income")},
    **{w: TransactionType.expense for w in all_words("expense")},
}
NO_CATEGORY_WORDS = all_words("no_category")


class RowError(ValueError):
    """A problem with one row: a text key from app/services/texts.py and its values."""

    def __init__(self, key: str, *args):
        super().__init__(key)
        self.key, self.args_ = key, args

    def text(self, lang: str | None) -> str:
        return tr(lang, self.key, *self.args_)


def _parse_date(value: str) -> date:
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d.%m.%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise RowError("err_date", value)


def _parse_amount(value: str) -> Decimal:
    raw = value
    value = re.sub(r"[\s ]|kč|czk|kc|руб|₽|€|\$", "", value.strip(), flags=re.I)
    if "," in value and "." in value:  # 1.250,50 or 1,250.50: the last separator is the decimal one
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    else:
        value = value.replace(",", ".")
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise RowError("err_amount", raw.strip()) from None
    if amount == 0:
        raise RowError("err_zero")
    if abs(amount) >= Decimal("10000000000"):
        raise RowError("err_big")
    return amount.quantize(Decimal("0.01"))


def _decode(body: bytes, lang: str | None) -> str:
    for enc in ("utf-8-sig", "cp1251", "cp1250"):
        try:
            return body.decode(enc)
        except UnicodeDecodeError:
            pass
    raise HTTPException(422, tr(lang, "file_encoding"))


@router.post("/import/transactions")
async def import_csv(
    request: Request,
    dry_run: bool = Query(False, description="Only check the file, save nothing"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Send the CSV file as the raw request body (Content-Type: text/csv).

    Returns how many operations were added, how many duplicates were skipped, and the rows with errors.
    Rows without errors are imported even if other rows have errors."""
    lang = user.lang
    body = await request.body()
    if not body.strip():
        raise HTTPException(422, tr(lang, "file_empty"))
    if len(body) > MAX_IMPORT_BYTES:
        raise HTTPException(413, tr(lang, "file_big"))
    text = _decode(body, lang)

    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        raise HTTPException(422, tr(lang, "file_empty"))

    header = [h.strip().lower() for h in rows[0]]
    cols: dict[str, int] = {}
    for i, h in enumerate(header):
        for field, names in HEADER_ALIASES.items():
            if h in names and field not in cols:
                cols[field] = i
    missing = [f for f in ("date", "amount") if f not in cols]
    if missing:
        raise HTTPException(422, tr(lang, "file_columns"))
    data_rows = rows[1:]
    if len(data_rows) > MAX_IMPORT_ROWS:
        raise HTTPException(413, tr(lang, "file_rows", MAX_IMPORT_ROWS))

    categories = {(c.name.lower(), c.type): c for c in db.scalars(select(Category).where(Category.user_id == user.id))}
    accounts_by_name = {a.name.casefold(): a for a in db.scalars(select(Account).where(Account.user_id == user.id))}
    main_account = default_account(db, user.id)
    existing = {
        (t.date, t.type, t.amount, t.category_id, t.account_id, (t.description or "").strip())
        for t in db.scalars(select(Transaction).where(Transaction.user_id == user.id))
    }

    def cell(row: list[str], field: str) -> str:
        i = cols.get(field)
        return row[i].strip() if i is not None and i < len(row) else ""

    imported, duplicates, error_count, created_categories = 0, 0, 0, []
    errors: list[dict] = []
    for line_no, row in enumerate(data_rows, start=2):
        try:
            tx_date = _parse_date(cell(row, "date"))
            amount = _parse_amount(cell(row, "amount"))
            type_text = cell(row, "type").lower()
            if type_text:
                tx_type = TYPE_WORDS.get(type_text)
                if tx_type is None:
                    raise RowError("err_type", cell(row, "type"))
            else:
                tx_type = TransactionType.expense if amount < 0 else TransactionType.income
            amount = abs(amount)
            description = cell(row, "description")[:255] or None

            category = None
            cat_name = cell(row, "category")[:50]
            if cat_name and cat_name.lower() not in NO_CATEGORY_WORDS:
                category = categories.get((cat_name.lower(), tx_type))
                if category is None:
                    category = Category(name=cat_name, type=tx_type, user_id=user.id)
                    if not dry_run:
                        db.add(category)
                        db.flush()
                    categories[(cat_name.lower(), tx_type)] = category
                    created_categories.append(cat_name)
            account = main_account
            acc_name = cell(row, "account")
            if acc_name:
                account = accounts_by_name.get(acc_name.casefold())
                if account is None:
                    raise RowError("err_no_account", acc_name)
                if account.archived:
                    raise RowError("err_archived", acc_name)
        except RowError as exc:
            error_count += 1
            if len(errors) < 50:
                errors.append({"row": line_no, "error": exc.text(lang)})
            continue

        key = (tx_date, tx_type, amount, category.id if category else None, account.id, description or "")
        if key in existing:
            duplicates += 1
            continue
        existing.add(key)
        imported += 1
        if not dry_run:
            db.add(
                Transaction(
                    user_id=user.id,
                    date=tx_date,
                    type=tx_type,
                    amount=amount,
                    description=description,
                    category_id=category.id if category else None,
                    account_id=account.id,
                    amount_base=base_amount(db, amount, account.currency, tx_date, user.base_currency),
                    source="import",
                )
            )

    if dry_run:
        db.rollback()
    else:
        db.commit()
    return {
        "imported": imported,
        "duplicates": duplicates,
        "errors": errors,
        "error_count": error_count,
        "created_categories": created_categories,
        "dry_run": dry_run,
    }
