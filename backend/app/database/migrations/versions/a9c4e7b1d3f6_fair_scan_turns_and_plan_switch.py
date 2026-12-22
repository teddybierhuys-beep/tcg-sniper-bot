"""when each shop link was last checked, and the plan a business moves to at its next payment

Revision ID: a9c4e7b1d3f6
Revises: f1b6c8d2e4a7
Create Date: 2026-12-22 20:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a9c4e7b1d3f6'
down_revision: Union[str, Sequence[str], None] = 'f1b6c8d2e4a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('product_watchlists', sa.Column('last_checked_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('workspaces', sa.Column('next_plan', sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column('workspaces', 'next_plan')
    op.drop_column('product_watchlists', 'last_checked_at')
