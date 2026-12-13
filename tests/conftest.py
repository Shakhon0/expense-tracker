import pytest


@pytest.fixture(autouse=True)
def _forget_rate_misses():
    """Each test brings its own fake ČNB files: don't carry 'currency was missing' over from another test."""
    from app import rates
    rates._misses.clear()
    rates._down_until.clear()
    yield
    rates._misses.clear()
    rates._down_until.clear()
