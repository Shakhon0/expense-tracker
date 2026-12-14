"""Fixtures used by every test: a clean database for each test and a logged-in client."""

import pytest

from app.core.database import Base, get_db
from app.core.ratelimit import limiter
from app.main import app
from app.services import rates
from tests.helpers import engine, new_client, override_get_db

app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def fresh_db():
    """Every test starts with empty tables and a fresh login limiter."""
    limiter.reset()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _forget_rate_misses():
    """Each test brings its own fake ČNB files: don't carry 'currency was missing' over from another test."""
    rates._misses.clear()
    rates._down_until.clear()
    yield
    rates._misses.clear()
    rates._down_until.clear()


@pytest.fixture
def client():
    """A client logged in as me@example.com."""
    return new_client()
