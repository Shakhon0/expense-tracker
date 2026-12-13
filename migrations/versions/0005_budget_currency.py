"""budget limits remember their currency

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-13

A limit is kept in the currency it was typed in («200 000 ₸») and shown in the user's
current main currency at today's ČNB rate, so switching the main currency back and forth
never changes the original number. Existing limits were typed in the owner's main currency.
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('budgets') as batch_op:
        batch_op.add_column(sa.Column('currency', sa.String(length=3), server_default='CZK', nullable=False))
    op.execute(
        "UPDATE budgets SET currency = COALESCE("
        "(SELECT users.base_currency FROM users WHERE users.id = budgets.user_id), 'CZK')"
    )


def downgrade() -> None:
    with op.batch_alter_table('budgets') as batch_op:
        batch_op.drop_column('currency')
