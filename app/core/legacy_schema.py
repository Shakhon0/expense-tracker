"""Tiny schema upgrade for databases created before user accounts existed.

New databases get the right schema from Base.metadata.create_all(). Old ones
(created by earlier versions of this project) lack the user_id columns, and
their categories table has a UNIQUE(name, type) constraint that would stop two
users from both having a category called "Еда". This module fixes both,
keeping all existing rows. It is safe to run on every start.

In a bigger project this is what Alembic is for.
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

OWNED_TABLES = ("categories", "transactions", "budgets", "recurring_rules")


def _has_old_category_constraint(engine: Engine) -> bool:
    insp = inspect(engine)
    for uc in insp.get_unique_constraints("categories"):
        if set(uc["column_names"]) == {"name", "type"}:
            return True
    # SQLite may report an unnamed UNIQUE only through the index list
    for ix in insp.get_indexes("categories"):
        if ix.get("unique") and set(ix["column_names"]) == {"name", "type"}:
            return True
    return False


def upgrade(engine: Engine) -> list[str]:
    done: list[str] = []
    insp = inspect(engine)
    tables = set(insp.get_table_names())

    with engine.begin() as conn:
        for table in OWNED_TABLES:
            if table not in tables:
                continue
            cols = {c["name"] for c in insp.get_columns(table)}
            if "user_id" not in cols:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN user_id INTEGER REFERENCES users(id)"))
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_user_id ON {table} (user_id)"))
                done.append(f"{table}: added user_id")

    if "categories" in tables and _has_old_category_constraint(engine):
        with engine.begin() as conn:
            if engine.dialect.name == "sqlite":
                # SQLite can't drop a constraint: rebuild the table with the same rows and ids.
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                conn.execute(
                    text("""
                    CREATE TABLE categories_new (
                        id INTEGER NOT NULL PRIMARY KEY,
                        user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                        name VARCHAR(50) NOT NULL,
                        type VARCHAR(7) NOT NULL,
                        CONSTRAINT uq_category_user_name_type UNIQUE (user_id, name, type)
                    )""")
                )
                conn.execute(
                    text(
                        "INSERT INTO categories_new (id, user_id, name, type) "
                        "SELECT id, user_id, name, type FROM categories"
                    )
                )
                conn.execute(text("DROP TABLE categories"))
                conn.execute(text("ALTER TABLE categories_new RENAME TO categories"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_categories_user_id ON categories (user_id)"))
            else:
                conn.execute(text("ALTER TABLE categories DROP CONSTRAINT IF EXISTS uq_category_name_type"))
                conn.execute(
                    text(
                        "ALTER TABLE categories ADD CONSTRAINT uq_category_user_name_type UNIQUE (user_id, name, type)"
                    )
                )
        done.append("categories: unique per user")
    return done


def claim_orphans(conn, user_id: int) -> None:
    """Give data created before accounts existed to the first registered user."""
    for table in OWNED_TABLES:
        conn.execute(text(f"UPDATE {table} SET user_id = :uid WHERE user_id IS NULL"), {"uid": user_id})  # nosec B608 - our own table names
