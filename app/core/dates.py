""" "Today" in the app's time zone.

The server runs in UTC, but people use the app in Prague: between midnight and 1–2 a.m.
UTC is still "yesterday". Everything that defaults to today uses this instead of date.today().
"""

import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

APP_TZ = ZoneInfo(os.getenv("APP_TZ", "Europe/Prague"))

MIN_YEAR, MAX_YEAR = 1990, 2100


def today() -> date:
    return datetime.now(APP_TZ).date()


def check_year(d: date | None) -> date | None:
    """Reject typos like 0202 or 2620 that would wreck totals and charts."""
    if d is not None and not (MIN_YEAR <= d.year <= MAX_YEAR):
        raise ValueError(f"Date must be between {MIN_YEAR} and {MAX_YEAR}")
    return d
