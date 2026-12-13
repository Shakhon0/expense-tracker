"""Exchange rates of the Czech National Bank (ČNB): how many CZK one unit of a currency costs.

* EUR, USD and ~30 other currencies: daily fixing, published every working day at 14:30.
  On weekends and holidays the last published rate applies.
* KZT and other "other currencies": published once a month (last working day) and valid
  for the whole following month.

Rates are cached in the exchange_rates table, so ČNB is asked at most once per day/month,
and the app keeps working with the last known rate if ČNB is unreachable.
"""

import logging
import time
import urllib.request
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ExchangeRate
from .timeutil import today as local_today

log = logging.getLogger("rates")

BASE = "CZK"
# Every currency the app accepts. Daily ones come from the ČNB fixing list,
# MONTHLY ones from the "other currencies" list (declared on the last working day of a month).
CURRENCIES = (
    "CZK", "EUR", "USD", "GBP", "CHF", "PLN", "HUF",   # Europe + dollar
    "TRY", "CNY", "JPY", "KRW",                        # Turkey and Asia
    "KZT", "UAH", "UZS", "KGS", "GEL",                 # CIS (monthly)
)
MONTHLY = {"KZT", "UAH", "UZS", "KGS", "GEL"}
CURRENCY_SYMBOLS = {
    "CZK": "Kč", "EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF", "PLN": "zł", "HUF": "Ft",
    "TRY": "₺", "CNY": "CN¥", "JPY": "JP¥", "KRW": "₩",
    "KZT": "₸", "UAH": "₴", "UZS": "UZS", "KGS": "KGS", "GEL": "₾",
}

DAILY_URL = (
    "https://www.cnb.cz/en/financial-markets/foreign-exchange-market/central-bank-exchange-rate-fixing/"
    "central-bank-exchange-rate-fixing/daily.txt?date={d:%d.%m.%Y}"
)
MONTHLY_URL = (
    "https://www.cnb.cz/en/financial-markets/foreign-exchange-market/fx-rates-of-other-currencies/"
    "fx-rates-of-other-currencies/fx_rates.txt?year={y}&month={m}"
)
# How old a cached rate may be and still count as "the rate for this day".
MAX_AGE = {False: timedelta(days=7), True: timedelta(days=45)}


class RateUnavailable(Exception):
    pass


def _download(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "moi-dengi/1.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return resp.read().decode("utf-8")


def parse(text: str) -> tuple[date, dict[str, Decimal]]:
    """Parse a ČNB txt file into (date it was declared, {code: CZK per 1 unit})."""
    lines = [ln.strip().strip('"') for ln in text.strip().splitlines() if ln.strip()]
    header = lines[0].split("#")[0].strip()
    declared = None
    for fmt in ("%d %b %Y", "%d.%m.%Y"):
        try:
            declared = datetime.strptime(header, fmt).date()
            break
        except ValueError:
            pass
    if declared is None:
        raise ValueError(f"unexpected ČNB header: {lines[0]!r}")
    rates = {}
    for line in lines[2:]:
        parts = line.split("|")
        if len(parts) != 5:
            continue
        _country, _name, amount, code, rate = parts
        rates[code.strip()] = Decimal(rate.replace(",", ".")) / Decimal(amount)
    return declared, rates


def _store(db: Session, declared: date, rates: dict[str, Decimal]) -> None:
    for code in CURRENCIES:
        if code == BASE or code not in rates:
            continue
        exists = db.get(ExchangeRate, (code, declared))
        if exists is None:
            db.add(ExchangeRate(currency=code, date=declared, rate=rates[code]))
    db.flush()


def _cached(db: Session, currency: str, on: date, max_age: timedelta | None) -> Decimal | None:
    stmt = (
        select(ExchangeRate)
        .where(ExchangeRate.currency == currency, ExchangeRate.date <= on)
        .order_by(ExchangeRate.date.desc())
        .limit(1)
    )
    if max_age is not None:
        stmt = stmt.where(ExchangeRate.date >= on - max_age)
    row = db.scalar(stmt)
    return Decimal(row.rate) if row else None


# (url, currency) → when ČNB's file was downloaded and still had no rate for that currency.
# Without this, a currency missing from ČNB would make every request download the file again.
MISS_TTL = 600  # seconds
_misses: dict[tuple[str, str], float] = {}


def _url_for(currency: str, on: date) -> str:
    if currency in MONTHLY:
        first = on.replace(day=1)
        prev = first - timedelta(days=1)  # declared at the end of the previous month
        return MONTHLY_URL.format(y=prev.year, m=prev.month)
    return DAILY_URL.format(d=on)


def _fetch(db: Session, currency: str, on: date) -> None:
    url = _url_for(currency, on)
    missed = _misses.get((url, currency))
    if missed is not None and time.monotonic() - missed < MISS_TTL:
        return  # asked ČNB a moment ago, the currency wasn't there
    declared, rates = parse(_download(url))
    _store(db, declared, rates)
    if currency not in rates:
        _misses[(url, currency)] = time.monotonic()


def rate(db: Session, currency: str, on: date | None = None) -> Decimal:
    """CZK for 1 unit of `currency` on the given day."""
    currency = currency.upper()
    if currency == BASE:
        return Decimal(1)
    if currency not in CURRENCIES:
        raise RateUnavailable(f"Unsupported currency {currency}")
    today = local_today()
    on = min(on or today, today)
    monthly = currency in MONTHLY
    found = _cached(db, currency, on, MAX_AGE[monthly])
    if found is not None:
        return found
    try:
        _fetch(db, currency, on)
    except Exception as exc:  # network down, ČNB changed format...
        log.warning("Could not download ČNB rates for %s on %s: %s", currency, on, exc)
    found = _cached(db, currency, on, MAX_AGE[monthly])
    if found is None:
        # Better a slightly old rate than no operation at all.
        found = _cached(db, currency, on, None) or _cached(db, currency, today, None)
    if found is None:
        raise RateUnavailable(f"No exchange rate for {currency} yet")
    return found


def convert(db: Session, amount: Decimal, from_cur: str, to_cur: str, on: date | None = None) -> Decimal:
    """Convert between any two supported currencies through CZK (ČNB rates of that day)."""
    from_cur, to_cur = from_cur.upper(), to_cur.upper()
    if from_cur == to_cur:
        return Decimal(amount).quantize(Decimal("0.01"))
    czk = Decimal(amount) * rate(db, from_cur, on)
    return (czk / rate(db, to_cur, on)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def to_base(db: Session, amount: Decimal, currency: str, on: date | None = None) -> Decimal:
    """Convert an amount to CZK, rounded to hellers."""
    if currency.upper() == BASE:
        return Decimal(amount).quantize(Decimal("0.01"))
    return (Decimal(amount) * rate(db, currency, on)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
