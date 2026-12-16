import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, false, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class MonitoringMethod(str, enum.Enum):
    official_api = "official_api"
    product_feed = "product_feed"
    public_page = "public_page"      # permitted public product pages
    manual = "manual"                # user checks manually via product links
    unsupported = "unsupported"


class ConnectionStatus(str, enum.Enum):
    unverified = "unverified"        # terms / technical access not yet checked
    active = "active"
    paused = "paused"
    error = "error"
    unsupported = "unsupported"


class Shop(TimestampMixin, Base):
    __tablename__ = "shops"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    website: Mapped[str] = mapped_column(String(255), nullable=False)
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    adapter_key: Mapped[str | None] = mapped_column(String(64))  # which code adapter handles it
    monitoring_method: Mapped[MonitoringMethod] = mapped_column(
        Enum(MonitoringMethod, native_enum=False), default=MonitoringMethod.manual, nullable=False
    )
    connection_status: Mapped[ConnectionStatus] = mapped_column(
        Enum(ConnectionStatus, native_enum=False), default=ConnectionStatus.unverified, nullable=False
    )
    terms_notes: Mapped[str | None] = mapped_column(Text)
    terms_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_successful_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    # Scanner settings. Automatic scanning only runs when the user has confirmed that the
    # shop's terms permit it (automation_permitted) AND recorded when they checked.
    automation_permitted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    scan_interval_minutes: Mapped[int] = mapped_column(Integer, default=30, server_default=text("30"), nullable=False)
    next_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    default_shipping_cents: Mapped[int | None] = mapped_column(Integer)          # per order
    free_shipping_from_cents: Mapped[int | None] = mapped_column(Integer)
    # Optional public sitemap (listed in the shop's robots.txt) used to discover new product pages.
    sitemap_url: Mapped[str | None] = mapped_column(String(500))
    sitemap_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    restrictions: Mapped[list["ShopRestriction"]] = relationship(back_populates="shop", cascade="all, delete-orphan")


class ShopRestriction(TimestampMixin, Base):
    """A retailer rule: purchase limit, no-resale clause, no-automation clause, etc."""

    __tablename__ = "shop_restrictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)  # e.g. max_per_order, no_automation, no_resale
    max_quantity: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(String(500))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    shop: Mapped[Shop] = relationship(back_populates="restrictions")
