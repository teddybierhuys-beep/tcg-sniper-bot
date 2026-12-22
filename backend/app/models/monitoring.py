import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.catalog import unique_shared_and_own
from app.models.workspace import SharedOrOwn, TenantScoped
from app.database.base import Base, utcnow


class StockStatus(str, enum.Enum):
    in_stock = "in_stock"
    out_of_stock = "out_of_stock"
    preorder = "preorder"
    unknown = "unknown"


class StockSnapshot(SharedOrOwn, Base):
    """One observation of one product at one shop, at one moment."""

    __tablename__ = "stock_snapshots"
    # Blocks duplicate snapshots. The index is for "the latest observation of this product here".
    __table_args__ = (*unique_shared_and_own("uq_stock_snapshots_product_shop_time", "product_id", "shop_id", "observed_at"),
                      Index("ix_stock_snapshots_product_shop_time", "product_id", "shop_id", "observed_at"))

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    stock_status: Mapped[StockStatus] = mapped_column(Enum(StockStatus, native_enum=False), nullable=False)
    quantity: Mapped[int | None] = mapped_column(Integer)
    price_cents: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="EUR", nullable=False)
    product_url: Mapped[str | None] = mapped_column(String(500))
    source: Mapped[str] = mapped_column(String(40), nullable=False)  # adapter key or "manual"
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class PriceKind(str, enum.Enum):
    retail = "retail"                # shop selling price
    asking = "asking"                # marketplace listing price (not a sale!)
    completed_sale = "completed_sale"


class PriceHistory(SharedOrOwn, Base):
    __tablename__ = "price_history"
    __table_args__ = (Index("ix_price_history_product_time", "product_id", "observed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="SET NULL"))
    kind: Mapped[PriceKind] = mapped_column(Enum(PriceKind, native_enum=False), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="EUR", nullable=False)
    source: Mapped[str] = mapped_column(String(60), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class ScanResult(str, enum.Enum):
    success = "success"
    error = "error"
    skipped = "skipped"


class ScannerLog(SharedOrOwn, Base):
    __tablename__ = "scanner_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="SET NULL"), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[ScanResult] = mapped_column(Enum(ScanResult, native_enum=False), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    http_status: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class Notification(TenantScoped, Base):
    """A detected event (restock, price drop, ...). dedupe_key makes sure the same event is
    only ever stored, and therefore sent, once. Delivery (Telegram) is added in Phase 7."""

    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("workspace_id", "dedupe_key", name="uq_notifications_dedupe_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), index=True)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="SET NULL"))
    url: Mapped[str | None] = mapped_column(String(500))
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class DiscoveredPage(Base):
    """A product page seen in a shop's sitemap. Used to alert on pages that newly appear."""

    __tablename__ = "discovered_pages"
    __table_args__ = (UniqueConstraint("shop_id", "url", name="uq_discovered_pages_shop_url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
