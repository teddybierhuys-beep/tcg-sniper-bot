"""account lock after wrong passwords, and two-step verification

Revision ID: c7e3a9d1f5b2
Revises: b6d2f8a4c0e1
Create Date: 2026-12-22 14:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c7e3a9d1f5b2'
down_revision: Union[str, Sequence[str], None] = 'b6d2f8a4c0e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('failed_logins', sa.Integer(), server_default='0', nullable=False))
        batch.add_column(sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column('totp_secret', sa.String(length=255), nullable=True))
        batch.add_column(sa.Column('totp_enabled', sa.Boolean(), server_default=sa.false(), nullable=False))
        batch.add_column(sa.Column('totp_last_step', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('recovery_codes', sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('users') as batch:
        for col in ('recovery_codes', 'totp_last_step', 'totp_enabled', 'totp_secret', 'locked_until',
                    'failed_logins'):
            batch.drop_column(col)
