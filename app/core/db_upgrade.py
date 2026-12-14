"""Bring the database schema up to date on startup with Alembic.

Three cases:
1. Empty database            -> run all migrations from scratch.
2. Database from before Alembic (tables made by create_all, possibly even
   before user accounts existed) -> the baseline revision "0001" creates only
   the tables that are missing, then the old one-off upgrade in
   app/core/legacy_schema.py fixes old columns/constraints, then newer migrations run.
3. Database already managed by Alembic -> just apply new migrations.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from app.core import legacy_schema as legacy

log = logging.getLogger("uvicorn.error")
ROOT = Path(__file__).resolve().parents[2]  # project root (app/core/ → ../..)
BASELINE = "0001"


def alembic_config(engine: Engine) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.attributes["skip_logging"] = True  # keep uvicorn's logging setup
    cfg.set_main_option("sqlalchemy.url", engine.url.render_as_string(hide_password=False).replace("%", "%%"))
    return cfg


def upgrade_database(engine: Engine) -> None:
    tables = set(inspect(engine).get_table_names())
    cfg = alembic_config(engine)
    if "alembic_version" not in tables and "transactions" in tables:
        log.info("Database from before Alembic found: bringing it to revision %s", BASELINE)
        command.upgrade(cfg, BASELINE)  # adds only the missing tables
        for change in legacy.upgrade(engine):
            log.info("Legacy DB upgrade: %s", change)
    command.upgrade(cfg, "head")
