import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.workspace import TenantScoped
from app.database.base import Base, TimestampMixin


class ProductWatchlist(TenantScoped, TimestampMixin, Base):
    """Which shop to watch for which product, and where (the product page URL)."""

    __tablename__ = "product_watchlists"
    __table_args__ = (UniqueConstraint("workspace_id", "product_id", "shop_id", name="uq_product_watchlists_product_shop"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    product_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_per_order: Mapped[int | None] = mapped_column(Integer)  # shop's own purchase limit for this product
    notes: Mapped[str | None] = mapped_column(Text)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # by the scanner

    product = relationship("Product", back_populates="watchlists")
    shop = relationship("Shop")

    @property
    def shop_name(self) -> str:
        return self.shop.name

    @property
    def shop_monitoring_method(self):
        return self.shop.monitoring_method


class ScheduleStatus(str, enum.Enum):
    planned = "planned"      # waiting for its monitoring start time
    active = "active"        # monitoring switched on
    paused = "paused"        # user paused it; never auto-activates


class ReleaseSchedule(TenantScoped, TimestampMixin, Base):
    """When monitoring for a set should start. One per set per workspace."""

    __tablename__ = "release_schedules"
    __table_args__ = (UniqueConstraint("workspace_id", "set_id", name="uq_release_schedules_set_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    set_id: Mapped[int] = mapped_column(ForeignKey("sets.id", ondelete="CASCADE"), index=True)
    monitoring_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    auto_activate: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[ScheduleStatus] = mapped_column(
        Enum(ScheduleStatus, native_enum=False), default=ScheduleStatus.planned, nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notify_days_before: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    set = relationship("PokemonSet", back_populates="schedule")
