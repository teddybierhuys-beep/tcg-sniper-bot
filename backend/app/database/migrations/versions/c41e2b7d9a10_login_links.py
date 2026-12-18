"""one-time login links

Revision ID: c41e2b7d9a10
Revises: bfc18ef9fefc
Create Date: 2026-12-17 18:40:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c41e2b7d9a10'
down_revision: Union[str, Sequence[str], None] = 'bfc18ef9fefc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('login_links',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_index(op.f('ix_login_links_user_id'), 'login_links', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_login_links_user_id'), table_name='login_links')
    op.drop_table('login_links')
