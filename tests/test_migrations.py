"""Alembic migrations must produce exactly the schema described by the models,
whatever state the database starts in."""

import os

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app import models  # noqa: F401
from app.core.database import Base
from app.core.db_upgrade import alembic_config, upgrade_database


def make_pre_alembic_db(eng):
    """The schema as create_all made it before Alembic existed (= revision 0001),
    without the alembic_version table. This is the state of the live database."""
    command.upgrade(alembic_config(eng), "0001")
    with eng.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))


def schema_diff(engine):
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        return compare_metadata(ctx, Base.metadata)


def sqlite_engine(tmp_path, name="db.sqlite"):
    return create_engine(f"sqlite:///{tmp_path / name}")


def test_empty_database_gets_full_schema(tmp_path):
    eng = sqlite_engine(tmp_path)
    upgrade_database(eng)
    assert schema_diff(eng) == []
    upgrade_database(eng)  # running again is a no-op
    assert schema_diff(eng) == []


def test_database_made_by_create_all_is_adopted(tmp_path):
    """This is the case of the live Neon database: tables exist, no alembic_version."""
    eng = sqlite_engine(tmp_path)
    make_pre_alembic_db(eng)
    with eng.begin() as c:
        c.execute(text("INSERT INTO users (id, email, password_hash) VALUES (1, 'a@b.cz', 'x')"))
        c.execute(
            text("INSERT INTO transactions (user_id, amount, type, date) VALUES (1, 10, 'expense', '2026-12-01')")
        )
    upgrade_database(eng)
    assert "alembic_version" in inspect(eng).get_table_names()
    assert schema_diff(eng) == []
    with eng.connect() as c:
        assert c.execute(text("SELECT count(*) FROM transactions")).scalar() == 1


def test_pre_accounts_database_is_upgraded(tmp_path):
    """Oldest format: exactly what the first version of the project created on the Mac."""
    eng = sqlite_engine(tmp_path)
    with eng.begin() as c:
        c.execute(
            text("""CREATE TABLE categories (id INTEGER NOT NULL, name VARCHAR(50) NOT NULL,
                          type VARCHAR(7) NOT NULL, PRIMARY KEY (id),
                          CONSTRAINT uq_category_name_type UNIQUE (name, type))""")
        )
        c.execute(
            text("""CREATE TABLE transactions (id INTEGER NOT NULL, amount NUMERIC(12, 2) NOT NULL,
                          type VARCHAR(7) NOT NULL, date DATE NOT NULL, description VARCHAR(255),
                          category_id INTEGER, created_at DATETIME DEFAULT (CURRENT_TIMESTAMP) NOT NULL,
                          PRIMARY KEY (id), FOREIGN KEY(category_id) REFERENCES categories (id) ON DELETE SET NULL)""")
        )
        for ix in ("type", "date", "category_id"):
            c.execute(text(f"CREATE INDEX ix_transactions_{ix} ON transactions ({ix})"))
        c.execute(text("INSERT INTO categories VALUES (1,'Еда','expense')"))
        c.execute(
            text(
                "INSERT INTO transactions (id, amount, type, date, description, category_id) VALUES (1,300,'expense','2026-11-01','Lidl',1)"
            )
        )
    upgrade_database(eng)
    with eng.connect() as c:
        assert c.execute(text("SELECT description FROM transactions")).scalar() == "Lidl"
        assert c.execute(text("SELECT user_id FROM transactions")).scalar() is None  # claimed by first signup
    # SQLite can't add a column with ON DELETE through ALTER TABLE, so the user_id
    # foreign keys added to old tables differ only in that clause (the app deletes
    # dependent rows itself). Anything else would be a real problem.
    leftovers = [d for d in schema_diff(eng) if d[0] not in ("remove_fk", "add_fk")]
    assert leftovers == []


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="set TEST_POSTGRES_URL to run on PostgreSQL")
def test_postgres_from_scratch_and_adopt():
    from app.core.database import normalize_url

    url = normalize_url(os.environ["TEST_POSTGRES_URL"])
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    upgrade_database(eng)
    assert schema_diff(eng) == []
    with eng.begin() as c:  # now pretend it was made before Alembic (like the live DB)
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    make_pre_alembic_db(eng)
    upgrade_database(eng)
    assert schema_diff(eng) == []
