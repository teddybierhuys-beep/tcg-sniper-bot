import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.workspace import TenantScoped
from app.database.base import Base, TimestampMixin, utcnow


class SaleRecord(TenantScoped, TimestampMixin, Base):
    """Units from one inventory lot (a registered purchase) that you sold."""

    __tablename__ = "sale_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    lot_id: Mapped[int] = mapped_column(ForeignKey("purchase_history.id", ondelete="CASCADE"), index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    sale_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)        # per unit, what the buyer paid
    platform: Mapped[str] = mapped_column(String(40), nullable=False)             # cardmarket, ebay, vinted, ...
    fees_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)   # total platform + payment fees
    shipping_cost_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # total you paid to ship
    other_costs_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)    # packaging etc.
    sold_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    reference: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # Set when the sale came from a Whatnot order (one Whatnot item can span two purchase lots).
    whatnot_item_id: Mapped[str | None] = mapped_column(String(32), index=True)


class DealDecision(str, enum.Enum):
    bought = "bought"
    skipped = "skipped"
    watching = "watching"


class DealRecord(TenantScoped, TimestampMixin, Base):
    """A decision on an opportunity, with the numbers as they were at that moment (for looking back)."""

    __tablename__ = "deal_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="SET NULL"))
    preparation_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_preparations.id", ondelete="SET NULL"), unique=True)
    decision: Mapped[DealDecision] = mapped_column(Enum(DealDecision, native_enum=False), nullable=False, index=True)
    reason: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    # Snapshot at decision time
    score: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str | None] = mapped_column(String(30))
    buy_price_cents: Mapped[int | None] = mapped_column(Integer)
    expected_resale_cents: Mapped[int | None] = mapped_column(Integer)
    expected_profit_cents: Mapped[int | None] = mapped_column(Integer)   # per unit, normal scenario
    market_median_cents: Mapped[int | None] = mapped_column(Integer)
    resale_from_market: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
