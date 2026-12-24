"""daily question counter for the assistant

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-24

assistant_usage: questions asked per user per day (the questions themselves are not stored).
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assistant_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.UniqueConstraint("user_id", "day", name="uq_assistant_usage"),
    )
    op.create_index("ix_assistant_usage_user_id", "assistant_usage", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_assistant_usage_user_id", "assistant_usage")
    op.drop_table("assistant_usage")
