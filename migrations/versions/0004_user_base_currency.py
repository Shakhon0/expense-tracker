"""user's main currency

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10

Everyone starts with CZK, so existing amount_base values (in CZK) stay correct.
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("base_currency", sa.String(length=3), server_default="CZK", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("base_currency")
