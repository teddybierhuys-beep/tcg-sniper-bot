"""Read-only copy of the seller's Whatnot data (Whatnot Seller API).

The app never changes anything on Whatnot: it only reads orders and listings.
"""
import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.workspace import TenantScoped
from app.database.base import Base, TimestampMixin


class WhatnotConnection(TenantScoped, TimestampMixin, Base):
    """The one Whatnot account connected to this app (shared by all logins, like the rest of the data)."""

    __tablename__ = "whatnot_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)   # never returned by the API
    token_hint: Mapped[str] = mapped_column(String(8), nullable=False)   # last 4 characters, to recognise it
    connected_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class WhatnotLink(TenantScoped, Base):
    """Which app product a Whatnot product (or, without a product id, a Whatnot title) is."""

    __tablename__ = "whatnot_links"
    __table_args__ = (UniqueConstraint("workspace_id", "key", name="uq_whatnot_links_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(300), nullable=False)   # "p:<whatnot product id>" or "t:<title>"
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)


class WhatnotListing(TenantScoped, Base):
    """One variant of a product in the seller's Whatnot inventory, as last read."""

    __tablename__ = "whatnot_listings"
    __table_args__ = (UniqueConstraint("workspace_id", "whatnot_product_id", "whatnot_variant_id", name="uq_whatnot_listings_variant"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    whatnot_product_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    whatnot_variant_id: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    variant: Mapped[str | None] = mapped_column(String(200))
    sku: Mapped[str | None] = mapped_column(String(120))
    price_cents: Mapped[int | None] = mapped_column(Integer)
    cost_cents: Mapped[int | None] = mapped_column(Integer)       # "cost per item" the seller entered on Whatnot
    currency: Mapped[str | None] = mapped_column(String(3))
    available_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    url: Mapped[str | None] = mapped_column(String(500))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WhatnotItemState(str, enum.Enum):
    booked = "booked"                # sale recorded in the app's inventory
    waiting = "waiting"              # order not paid / not final yet
    needs_link = "needs_link"        # we don't know which app product this is
    no_stock = "no_stock"            # known product, but not enough units in the app's stock
    cancelled = "cancelled"          # cancelled or failed on Whatnot (a booked sale is removed again)
    other_currency = "other_currency"


class WhatnotOrderItem(TenantScoped, Base):
    """One sold item from a Whatnot order."""

    __tablename__ = "whatnot_order_items"
    __table_args__ = (UniqueConstraint("workspace_id", "whatnot_item_id", name="uq_whatnot_order_items_whatnot_item_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    whatnot_item_id: Mapped[str] = mapped_column(String(32), nullable=False)
    whatnot_order_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    whatnot_product_id: Mapped[str | None] = mapped_column(String(32), index=True)
    order_status: Mapped[str] = mapped_column(String(30), nullable=False)
    transaction_type: Mapped[str | None] = mapped_column(String(30))
    ordered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    fees_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)   # estimate, from the fee settings
    order_url: Mapped[str | None] = mapped_column(String(500))
    state: Mapped[WhatnotItemState] = mapped_column(Enum(WhatnotItemState, native_enum=False, length=20),
                                                    nullable=False, index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
