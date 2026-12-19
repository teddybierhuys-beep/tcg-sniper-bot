"""founder discount, currency and billing period per workspace; public waiting list

Revision ID: a1c3e5f7b9d2
Revises: e8b2f4a6c1d3
Create Date: 2026-12-19 10:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a1c3e5f7b9d2'
down_revision: Union[str, Sequence[str], None] = 'e8b2f4a6c1d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Plain ADD COLUMN (no table rebuild): on SQLite a rebuild of workspaces would hit the
    # foreign keys of every table that points at it.
    op.add_column('workspaces', sa.Column('founder', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('workspaces', sa.Column('discount_pct', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('workspaces', sa.Column('currency', sa.String(length=3), server_default='EUR', nullable=False))
    op.add_column('workspaces', sa.Column('billing_interval', sa.String(length=5), server_default='month',
                                          nullable=False))
    # Businesses that already signed up got the launch offer: they are founders.
    op.execute("UPDATE workspaces SET founder = TRUE, discount_pct = 20 WHERE is_platform = FALSE AND plan <> 'free'")

    op.create_table('waitlist_entries',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('code', sa.String(length=16), nullable=False),
    sa.Column('referred_by_id', sa.Integer(), nullable=True),
    sa.Column('language', sa.String(length=2), server_default='nl', nullable=False),
    sa.Column('country', sa.String(length=2), nullable=True),
    sa.Column('platforms', sa.String(length=200), nullable=True),
    sa.Column('monthly_sales', sa.String(length=20), nullable=True),
    sa.Column('consent_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('converted_workspace_id', sa.Integer(), nullable=True),
    sa.Column('bonus_days_granted', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['referred_by_id'], ['waitlist_entries.id'],
                            name=op.f('fk_waitlist_entries_referred_by_id_waitlist_entries'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['converted_workspace_id'], ['workspaces.id'],
                            name=op.f('fk_waitlist_entries_converted_workspace_id_workspaces'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_waitlist_entries')),
    sa.UniqueConstraint('email', name=op.f('uq_waitlist_entries_email')),
    sa.UniqueConstraint('code', name=op.f('uq_waitlist_entries_code')),
    )
    op.create_index('ix_waitlist_entries_referred_by_id', 'waitlist_entries', ['referred_by_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_waitlist_entries_referred_by_id', table_name='waitlist_entries')
    op.drop_table('waitlist_entries')
    with op.batch_alter_table('workspaces', schema=None) as batch_op:
        batch_op.drop_column('billing_interval')
        batch_op.drop_column('currency')
        batch_op.drop_column('discount_pct')
        batch_op.drop_column('founder')
