import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, utcnow
from app.models.workspace import SharedOrOwn


class MarketPriceKind(str, enum.Enum):
    asking = "asking"                  # a seller's listing price: NOT a sale
    completed_sale = "completed_sale"  # an actual sale price


class MatchConfidence(str, enum.Enum):
    verified = "verified"      # user confirmed or matched by EAN/GTIN
    keyword = "keyword"        # found by name search; needs review before it counts
    rejected = "rejected"      # user said: not this product


class MarketSale(SharedOrOwn, Base):
    """One market price observation for a product (listing or completed sale)."""

    __tablename__ = "market_sales"
    __table_args__ = (
        UniqueConstraint("product_id", "source", "external_id", name="uq_market_sales_source_external"),
        Index("ix_market_sales_product_kind_time", "product_id", "kind", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)       # cardmarket, ebay, ebay_browse, vinted, other
    kind: Mapped[MarketPriceKind] = mapped_column(Enum(MarketPriceKind, native_enum=False), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    shipping_cents: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="EUR", nullable=False)
    condition: Mapped[str | None] = mapped_column(String(40))             # sealed / new / used ...
    country: Mapped[str | None] = mapped_column(String(2))
    url: Mapped[str | None] = mapped_column(String(500))
    title: Mapped[str | None] = mapped_column(String(300))
    external_id: Mapped[str | None] = mapped_column(String(120))          # e.g. eBay itemId, for de-duplication
    match_confidence: Mapped[MatchConfidence] = mapped_column(
        Enum(MatchConfidence, native_enum=False), default=MatchConfidence.verified, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)  # sale date for sales
    notes: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class MarketListingStats(SharedOrOwn, Base):
    """Summary of the listings seen in one market check (used for saturation analysis)."""

    __tablename__ = "market_listing_stats"
    __table_args__ = (Index("ix_market_listing_stats_product_time", "product_id", "observed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    listing_count: Mapped[int] = mapped_column(Integer, nullable=False)
    lowest_cents: Mapped[int | None] = mapped_column(Integer)
    highest_cents: Mapped[int | None] = mapped_column(Integer)
    median_cents: Mapped[int | None] = mapped_column(Integer)
    match_confidence: Mapped[MatchConfidence] = mapped_column(Enum(MatchConfidence, native_enum=False), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
