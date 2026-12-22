"""each business's own targets per product, and own rows in the catalogue and observations

Revision ID: f1b6c8d2e4a7
Revises: c7e3a9d1f5b2
Create Date: 2026-12-22 17:00:00

Target prices, quantities and notes move from the shared product to product_plans, one row per
business. Until now only the app owner's business could set them, so they go to that workspace.
The old columns stay on products (unused, no longer read): the version of the app that is still
running during the deploy keeps working, and going back stays possible.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f1b6c8d2e4a7'
down_revision: Union[str, Sequence[str], None] = 'c7e3a9d1f5b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FIELDS = "target_price_cents, max_price_cents, expected_resale_cents, desired_quantity, max_quantity, notes"
SHARED_OR_OWN = ["sets", "products", "product_identifiers", "stock_snapshots", "price_history", "scanner_logs",
                 "market_sales", "market_listing_stats"]
# table: (constraint, columns): unique per business, plus unique among the shared rows
UNIQUES = {
    "sets": ("uq_sets_code_language", ["code", "language"]),
    "products": ("uq_products_set_name_language", ["set_id", "name", "language"]),
    "product_identifiers": ("uq_product_identifiers_kind_value_shop", ["kind", "value", "shop_id"]),
    "stock_snapshots": ("uq_stock_snapshots_product_shop_time", ["product_id", "shop_id", "observed_at"]),
}
SHARED = sa.text("workspace_id IS NULL")


def upgrade() -> None:
    op.create_table(
        'product_plans',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('target_price_cents', sa.Integer(), nullable=True),
        sa.Column('max_price_cents', sa.Integer(), nullable=True),
        sa.Column('expected_resale_cents', sa.Integer(), nullable=True),
        sa.Column('desired_quantity', sa.Integer(), nullable=True),
        sa.Column('max_quantity', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], name=op.f('fk_product_plans_product_id_products'),
                                ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_product_plans_workspace_id_workspaces'),
                                ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_product_plans')),
        sa.UniqueConstraint('workspace_id', 'product_id', name='uq_product_plans_product'),
    )
    op.create_index(op.f('ix_product_plans_product_id'), 'product_plans', ['product_id'])
    op.create_index(op.f('ix_product_plans_workspace_id'), 'product_plans', ['workspace_id'])
    any_set = " OR ".join(f"p.{f} IS NOT NULL" for f in FIELDS.split(", "))
    op.execute(f"INSERT INTO product_plans (product_id, {FIELDS}, workspace_id, created_at, updated_at) "
               f"SELECT p.id, {', '.join('p.' + f for f in FIELDS.split(', '))}, w.id, p.created_at, p.updated_at "
               f"FROM products p CROSS JOIN (SELECT MIN(id) AS id FROM workspaces WHERE is_platform) w "
               f"WHERE w.id IS NOT NULL AND ({any_set})")

    for table in SHARED_OR_OWN:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column('workspace_id', sa.Integer(), nullable=True))
            batch.create_foreign_key(f'fk_{table}_workspace_id_workspaces', 'workspaces', ['workspace_id'], ['id'],
                                     ondelete='CASCADE')
            batch.create_index(f'ix_{table}_workspace_id', ['workspace_id'])
            if table in UNIQUES:
                name, columns = UNIQUES[table]
                batch.drop_constraint(name, type_='unique')
                batch.create_unique_constraint(name, ['workspace_id', *columns])
            if table == "market_sales":   # the same listing can belong to one business's own product too
                batch.drop_constraint('uq_market_sales_source_external', type_='unique')
                batch.create_unique_constraint('uq_market_sales_source_external', ['product_id', 'source', 'external_id'])
    # An EAN without a shop was never unique in SQL (NULL shop); the app checks that itself.
    for name, columns, table in ((n, c, t) for t, (n, c) in UNIQUES.items()):
        op.create_index(name + '_shared', table, columns, unique=True, sqlite_where=SHARED, postgresql_where=SHARED)
    op.create_index('ix_stock_snapshots_product_shop_time', 'stock_snapshots', ['product_id', 'shop_id', 'observed_at'])

    with op.batch_alter_table('workspaces') as batch:
        batch.add_column(sa.Column('billing_started_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Customers' own rows can't exist in the old layout (they would become visible to everyone), so
    they are removed. The app owner's targets are copied back to the products."""
    with op.batch_alter_table('workspaces') as batch:
        batch.drop_column('billing_started_at')
    for table in reversed(SHARED_OR_OWN):
        op.execute(f"DELETE FROM {table} WHERE workspace_id IS NOT NULL")
    for field in FIELDS.split(", "):
        op.execute(f"UPDATE products SET {field} = (SELECT pp.{field} FROM product_plans pp JOIN workspaces w "
                   f"ON w.id = pp.workspace_id AND w.is_platform WHERE pp.product_id = products.id)")
    op.drop_index('ix_stock_snapshots_product_shop_time', 'stock_snapshots')
    for table, (name, _) in UNIQUES.items():
        op.drop_index(name + '_shared', table)
    for table in SHARED_OR_OWN:
        with op.batch_alter_table(table) as batch:
            if table in UNIQUES:
                name, columns = UNIQUES[table]
                batch.drop_constraint(name, type_='unique')
                batch.create_unique_constraint(name, columns)
            if table == "market_sales":
                batch.drop_constraint('uq_market_sales_source_external', type_='unique')
                batch.create_unique_constraint('uq_market_sales_source_external', ['source', 'external_id'])
            batch.drop_index(f'ix_{table}_workspace_id')
            batch.drop_constraint(f'fk_{table}_workspace_id_workspaces', type_='foreignkey')
            batch.drop_column('workspace_id')
    op.drop_table('product_plans')
