"""who agreed to which version of the terms, and when

Revision ID: b6d2f8a4c0e1
Revises: a1c3e5f7b9d2
Create Date: 2026-12-22 13:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b6d2f8a4c0e1'
down_revision: Union[str, Sequence[str], None] = 'a1c3e5f7b9d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('terms_acceptances',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.String(length=20), nullable=False),
    sa.Column('text_sha256', sa.String(length=64), nullable=False),
    sa.Column('business_use', sa.Boolean(), server_default=sa.false(), nullable=False),
    sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('workspace_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_terms_acceptances_user_id_users'),
                            ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'],
                            name=op.f('fk_terms_acceptances_workspace_id_workspaces'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_terms_acceptances')),
    sa.UniqueConstraint('user_id', 'version', name=op.f('uq_terms_acceptances_user_id')),
    )
    op.create_index(op.f('ix_terms_acceptances_workspace_id'), 'terms_acceptances', ['workspace_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_terms_acceptances_workspace_id'), table_name='terms_acceptances')
    op.drop_table('terms_acceptances')
