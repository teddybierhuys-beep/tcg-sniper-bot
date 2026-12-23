"""waiting list: when someone confirmed their e-mail address

Revision ID: a9d4c2e7f3b1
Revises: f1b6c8d2e4a7
Create Date: 2026-12-22 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a9d4c2e7f3b1'
down_revision: Union[str, Sequence[str], None] = 'f1b6c8d2e4a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('waitlist_entries', sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('waitlist_entries') as batch:
        batch.drop_column('confirmed_at')
