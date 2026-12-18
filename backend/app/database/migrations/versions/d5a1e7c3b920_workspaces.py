"""workspaces: separate data per business, sales platforms, sign-up e-mail

Revision ID: d5a1e7c3b920
Revises: c41e2b7d9a10
Create Date: 2026-12-18 12:00:00

Existing data (from before workspaces) is moved into workspace 1, which becomes the app owner's
own ("platform") workspace: never billed, and allowed to manage the shared catalogue.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd5a1e7c3b920'
down_revision: Union[str, Sequence[str], None] = 'c41e2b7d9a10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = [
    "users", "user_settings", "product_watchlists", "release_schedules", "notifications",
    "purchase_preparations", "purchase_history", "acquisition_plans", "acquisition_plan_lines",
    "supplier_leads", "supplier_quotes", "budget_allocations", "sale_records", "deal_records",
    "whatnot_connections", "whatnot_links", "whatnot_listings", "whatnot_order_items",
]
# table: (old unique constraint, new columns) -- same name, now per workspace
UNIQUES = {
    "notifications": ("uq_notifications_dedupe_key", ["workspace_id", "dedupe_key"]),
    "product_watchlists": ("uq_product_watchlists_product_shop", ["workspace_id", "product_id", "shop_id"]),
    "release_schedules": ("uq_release_schedules_set_id", ["workspace_id", "set_id"]),
    "supplier_leads": ("uq_supplier_leads_name", ["workspace_id", "name"]),
    "whatnot_links": ("uq_whatnot_links_key", ["workspace_id", "key"]),
    "whatnot_listings": ("uq_whatnot_listings_variant", ["workspace_id", "whatnot_product_id", "whatnot_variant_id"]),
    "whatnot_order_items": ("uq_whatnot_order_items_whatnot_item_id", ["workspace_id", "whatnot_item_id"]),
}
OLD_UNIQUE_COLUMNS = {
    "notifications": ["dedupe_key"], "product_watchlists": ["product_id", "shop_id"], "release_schedules": ["set_id"],
    "supplier_leads": ["name"], "whatnot_links": ["key"], "whatnot_listings": ["whatnot_product_id", "whatnot_variant_id"],
    "whatnot_order_items": ["whatnot_item_id"],
}


def upgrade() -> None:
    op.create_table('workspaces',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('is_platform', sa.Boolean(), server_default=sa.false(), nullable=False),
    sa.Column('plan', sa.String(length=20), server_default='trial', nullable=False),
    sa.Column('status', sa.String(length=20), server_default='active', nullable=False),
    sa.Column('trial_ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('paid_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('billing_customer_id', sa.String(length=64), nullable=True),
    sa.Column('billing_subscription_id', sa.String(length=64), nullable=True),
    sa.Column('ai_month', sa.String(length=7), nullable=True),
    sa.Column('ai_questions_used', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('terms_accepted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_workspaces'))
    )

    conn = op.get_bind()
    has_data = any(conn.execute(sa.text(f"SELECT 1 FROM {t} LIMIT 1")).first() for t in TENANT_TABLES)
    if has_data:
        workspaces = sa.table('workspaces', sa.column('id', sa.Integer), sa.column('name', sa.String),
                              sa.column('is_platform', sa.Boolean), sa.column('plan', sa.String),
                              sa.column('status', sa.String), sa.column('created_at', sa.DateTime(timezone=True)),
                              sa.column('updated_at', sa.DateTime(timezone=True)))
        now = sa.func.now() if conn.dialect.name != "sqlite" else sa.text("CURRENT_TIMESTAMP")
        op.execute(workspaces.insert().values(id=1, name="Mijn bedrijf", is_platform=True, plan="free",
                                              status="active", created_at=now, updated_at=now))
        if conn.dialect.name == "postgresql":
            op.execute("SELECT setval(pg_get_serial_sequence('workspaces', 'id'), 1)")

    for table in TENANT_TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column('workspace_id', sa.Integer(), nullable=True))
        op.execute(f"UPDATE {table} SET workspace_id = 1")
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.alter_column('workspace_id', existing_type=sa.Integer(), nullable=False)
            batch_op.create_foreign_key(f'fk_{table}_workspace_id_workspaces', 'workspaces', ['workspace_id'], ['id'],
                                        ondelete='CASCADE')
            batch_op.create_index(f'ix_{table}_workspace_id', ['workspace_id'], unique=False)
            if table in UNIQUES:
                name, cols = UNIQUES[table]
                batch_op.drop_constraint(name, type_='unique')
                batch_op.create_unique_constraint(name, cols)
            if table == "user_settings":
                batch_op.create_unique_constraint('uq_user_settings_workspace_id', ['workspace_id'])
            if table == "release_schedules":
                batch_op.create_index('ix_release_schedules_set_id', ['set_id'], unique=False)
            if table == "users":
                batch_op.add_column(sa.Column('email', sa.String(length=254), nullable=True))
                batch_op.create_unique_constraint('uq_users_email', ['email'])

    op.create_table('sales_platforms',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('commission_pct', sa.Numeric(precision=5, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('payment_pct', sa.Numeric(precision=5, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('fixed_fee_cents', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('commission_cap_cents', sa.Integer(), nullable=True),
    sa.Column('enabled', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('sort_order', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('workspace_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_sales_platforms_workspace_id_workspaces'),
                            ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_platforms')),
    sa.UniqueConstraint('workspace_id', 'key', name='uq_sales_platforms_key')
    )
    op.create_index('ix_sales_platforms_workspace_id', 'sales_platforms', ['workspace_id'], unique=False)


def downgrade() -> None:
    """Only safe while there is a single workspace (workspace 1)."""
    op.drop_index('ix_sales_platforms_workspace_id', table_name='sales_platforms')
    op.drop_table('sales_platforms')
    for table in reversed(TENANT_TABLES):
        with op.batch_alter_table(table, schema=None) as batch_op:
            if table == "users":
                batch_op.drop_constraint('uq_users_email', type_='unique')
                batch_op.drop_column('email')
            if table == "release_schedules":
                batch_op.drop_index('ix_release_schedules_set_id')
            if table == "user_settings":
                batch_op.drop_constraint('uq_user_settings_workspace_id', type_='unique')
            if table in UNIQUES:
                name, _ = UNIQUES[table]
                batch_op.drop_constraint(name, type_='unique')
                batch_op.create_unique_constraint(name, OLD_UNIQUE_COLUMNS[table])
            batch_op.drop_index(f'ix_{table}_workspace_id')
            batch_op.drop_constraint(f'fk_{table}_workspace_id_workspaces', type_='foreignkey')
            batch_op.drop_column('workspace_id')
    op.drop_table('workspaces')
