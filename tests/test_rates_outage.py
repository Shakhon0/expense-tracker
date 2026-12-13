"""ČNB unreachable (real incident on Render, 13 Dec 2026): crowns were shown as tenge.

Rules checked here:
  * an amount that couldn't be converted is never counted under another currency's sign;
  * the page is told how many operations are waiting for a rate;
  * once a rate is available they are converted by themselves;
  * the JSON API and the txt files back each other up, and a failed source is not hammered.
"""

import json
from contextlib import contextmanager
from decimal import Decimal

import pytest

from app import rates
from app.timeutil import today
from tests.test_api import client, fresh_db, new_client  # noqa: F401

DAY = today()
TXT_DAILY = f"{DAY:%d %b %Y} #238\nCountry|Currency|Amount|Code|Rate\nEMU|euro|1|EUR|24.495\nUSA|dollar|1|USD|22.647\n"
TXT_MONTHLY = "30 Nov 2026 #11\nCountry|Currency|Amount|Code|Rate\nKazakhstan|tenge|100|KZT|4.901\n"
API_DAILY = json.dumps({"rates": [
    {"validFor": DAY.isoformat(), "amount": 1, "currencyCode": "EUR", "rate": 24.495},
    {"validFor": DAY.isoformat(), "amount": 1, "currencyCode": "USD", "rate": 22.647}]})
API_MONTHLY = json.dumps({"rates": [{"validFor": "2026-11-30", "amount": 100, "currencyCode": "KZT", "rate": 4.901}]})


class Net:
    """Fake internet: which sources answer, and every URL that was asked."""
    def __init__(self):
        self.up = {"api": True, "txt": True}
        self.calls: list[str] = []

    def __call__(self, url):
        self.calls.append(url)
        src = "api" if "api.cnb.cz" in url else "txt"
        if not self.up[src]:
            raise TimeoutError("timed out")
        if src == "api":
            return API_MONTHLY if "daily-month" in url else API_DAILY
        return TXT_MONTHLY if "fx_rates" in url else TXT_DAILY


@pytest.fixture
def net(monkeypatch):
    n = Net()
    monkeypatch.setattr(rates, "_download", n)
    return n


def month_stats(client):
    return client.get(f"/stats/monthly?year={DAY.year}&month={DAY.month}").json()


def test_crowns_are_never_shown_as_tenge(client, net):
    for amount, kind in (("100000", "income"), ("50000", "income"), ("5000", "expense")):
        client.post("/transactions", json={"amount": amount, "type": kind, "date": DAY.isoformat()})

    net.up = {"api": False, "txt": False}  # ČNB unreachable while the main currency changes
    rates._down_until.clear()
    assert client.patch("/auth/settings", json={"base_currency": "KZT"}).status_code == 200
    m = month_stats(client)
    assert Decimal(m["income"]) == 0 and Decimal(m["expense"]) == 0  # not 150 000 "₸"
    assert m["not_converted"] == 3

    net.up = {"api": True, "txt": True}  # ČNB is back: the next look converts them
    rates._down_until.clear()
    m = month_stats(client)
    assert m["not_converted"] == 0
    # 150 000 Kč ÷ 0.04901 Kč/₸
    assert Decimal(m["income"]) == (Decimal("150000") / Decimal("0.04901")).quantize(Decimal("0.01"))


def test_json_api_is_used_first(client, net):
    with session() as db:
        assert rates.convert(db, Decimal("100"), "EUR", "CZK") == Decimal("2449.50")
    assert any("api.cnb.cz" in u for u in net.calls)
    assert not any("www.cnb.cz" in u for u in net.calls)


def test_txt_files_back_up_the_api(client, net):
    net.up["api"] = False
    with session() as db:
        assert rates.convert(db, Decimal("100"), "EUR", "CZK") == Decimal("2449.50")
    assert any("www.cnb.cz" in u for u in net.calls)


def test_a_failed_source_is_not_hammered(client, net):
    net.up = {"api": False, "txt": False}
    with session() as db:
        for _ in range(5):
            with pytest.raises(rates.RateUnavailable):
                rates.rate(db, "GBP")
    assert len(net.calls) == 2  # one try per source, then both are skipped for a while


@contextmanager
def session():
    """A database session that is always closed (an open one blocks Postgres between tests)."""
    from app.database import get_db
    from app.main import app
    gen = app.dependency_overrides.get(get_db, get_db)()
    try:
        yield next(gen)
    finally:
        gen.close()
