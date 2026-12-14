"""Shared test setup: a throwaway database and helpers that create logged-in clients."""

import os

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import normalize_url
from app.main import app

# By default the tests use an in-memory SQLite database. Set TEST_POSTGRES_URL to run the
# same tests on PostgreSQL, like the live server (CI does both).
if os.getenv("TEST_POSTGRES_URL"):
    engine = create_engine(normalize_url(os.environ["TEST_POSTGRES_URL"]))
else:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


def new_client(email="me@example.com", password="secret123", lang=None):
    """A test client already registered and logged in as `email`."""
    c = TestClient(app)
    body = {"email": email, "password": password}
    if lang:
        body["lang"] = lang
    r = c.post("/auth/register", json=body)
    assert r.status_code == 201, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return c


def lang_client(lang, email="lang@example.com"):
    """A logged-in client whose interface language is `lang`."""
    return new_client(email, lang=lang)


def make_cat(client, name, type_):
    r = client.post("/categories", json={"name": name, "type": type_})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def make_tx(client, amount, type_, day, category_id=None, description=None):
    r = client.post(
        "/transactions",
        json={
            "amount": amount,
            "type": type_,
            "date": day,
            "category_id": category_id,
            "description": description,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()
