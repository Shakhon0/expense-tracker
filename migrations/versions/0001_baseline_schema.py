"""baseline schema: everything up to accounts, budgets and recurring payments

Idempotent on purpose: databases created before Alembic (by create_all) already
have some of these tables, so each table is created only if it is missing.
See app/db_setup.py.

Revision ID: 0001
Revises:
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# One shared enum type; on PostgreSQL it is created once, explicitly, below.
TX_TYPE = postgresql.ENUM("income", "expense", name="transactiontype", create_type=False)


def _missing(table: str) -> bool:
    return table not in sa.inspect(op.get_bind()).get_table_names()


revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        TX_TYPE.create(op.get_bind(), checkfirst=True)

    if _missing("users"):
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("users", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_users_email"), ["email"], unique=True)

    if _missing("categories"):
        op.create_table(
            "categories",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("name", sa.String(length=50), nullable=False),
            sa.Column("type", TX_TYPE, nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "name", "type", name="uq_category_user_name_type"),
        )
        with op.batch_alter_table("categories", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_categories_user_id"), ["user_id"], unique=False)

    if _missing("budgets"):
        op.create_table(
            "budgets",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("category_id", sa.Integer(), nullable=False),
            sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
            sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("category_id"),
        )
        with op.batch_alter_table("budgets", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_budgets_user_id"), ["user_id"], unique=False)

    if _missing("recurring_rules"):
        op.create_table(
            "recurring_rules",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column("type", TX_TYPE, nullable=False),
            sa.Column("category_id", sa.Integer(), nullable=True),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("day_of_month", sa.Integer(), nullable=False),
            sa.Column("start_date", sa.Date(), nullable=False),
            sa.Column("active", sa.Boolean(), nullable=False),
            sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("recurring_rules", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_recurring_rules_user_id"), ["user_id"], unique=False)

    if _missing("transactions"):
        op.create_table(
            "transactions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column("type", TX_TYPE, nullable=False),
            sa.Column("date", sa.Date(), nullable=False),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("category_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
            sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("transactions", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_transactions_category_id"), ["category_id"], unique=False)
            batch_op.create_index(batch_op.f("ix_transactions_date"), ["date"], unique=False)
            batch_op.create_index(batch_op.f("ix_transactions_type"), ["type"], unique=False)
            batch_op.create_index(batch_op.f("ix_transactions_user_id"), ["user_id"], unique=False)

    if _missing("recurring_runs"):
        op.create_table(
            "recurring_runs",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("rule_id", sa.Integer(), nullable=False),
            sa.Column("period", sa.String(length=7), nullable=False),
            sa.Column("transaction_id", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["rule_id"], ["recurring_rules.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_id", "period", name="uq_run_rule_period"),
        )


def downgrade() -> None:
    op.drop_table("recurring_runs")
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_transactions_user_id"))
        batch_op.drop_index(batch_op.f("ix_transactions_type"))
        batch_op.drop_index(batch_op.f("ix_transactions_date"))
        batch_op.drop_index(batch_op.f("ix_transactions_category_id"))

    op.drop_table("transactions")
    with op.batch_alter_table("recurring_rules", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_recurring_rules_user_id"))

    op.drop_table("recurring_rules")
    with op.batch_alter_table("budgets", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_budgets_user_id"))

    op.drop_table("budgets")
    with op.batch_alter_table("categories", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_categories_user_id"))

    op.drop_table("categories")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_users_email"))

    op.drop_table("users")
    if op.get_bind().dialect.name == "postgresql":
        TX_TYPE.drop(op.get_bind(), checkfirst=True)
