from datetime import datetime

from sqlalchemy import UniqueConstraint, JSON, Boolean, DateTime, Integer, Numeric, String, Text, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.workspace import TenantScoped
from app.database.base import Base, TimestampMixin


class UserSettings(TenantScoped, TimestampMixin, Base):
    """A business's preferences: exactly one row per workspace."""

    __tablename__ = "user_settings"
    __table_args__ = (UniqueConstraint("workspace_id", name="uq_user_settings_workspace_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), default="EUR", nullable=False)
    country: Mapped[str] = mapped_column(String(2), default="NL", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Amsterdam", nullable=False)
    theme: Mapped[str] = mapped_column(String(10), default="dark", nullable=False)

    # Profit assumptions (all editable; they are assumptions, not facts)
    marketplace_fee_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=5, server_default=text("5"), nullable=False)
    payment_fee_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=0, server_default=text("0"), nullable=False)
    payment_fee_fixed_cents: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    outbound_shipping_cents: Mapped[int] = mapped_column(Integer, default=500, server_default=text("500"), nullable=False)
    packaging_cents: Mapped[int] = mapped_column(Integer, default=100, server_default=text("100"), nullable=False)
    other_costs_cents: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    tax_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=0, server_default=text("0"), nullable=False)
    # Opportunity thresholds
    min_profit_cents: Mapped[int] = mapped_column(Integer, default=1000, server_default=text("1000"), nullable=False)
    min_margin_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=15, server_default=text("15"), nullable=False)
    min_roi_pct: Mapped[float] = mapped_column(Numeric(6, 2), default=20, server_default=text("20"), nullable=False)
    # Budget (None = not configured: purchases are then flagged, not silently allowed)
    total_budget_cents: Mapped[int | None] = mapped_column(Integer)
    max_purchase_cents: Mapped[int | None] = mapped_column(Integer)
    # Whatnot fees (editable: check your own Whatnot payout statement). Commission on the item
    # price; payment processing on the order total plus a fixed amount per order.
    whatnot_commission_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=8, server_default=text("8"), nullable=False)
    whatnot_processing_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=2.9, server_default=text("2.9"), nullable=False)
    whatnot_processing_fixed_cents: Mapped[int] = mapped_column(Integer, default=30, server_default=text("30"), nullable=False)
    # "Release mode" switched on by hand: faster checks at every shop until this moment.
    release_boost_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Telegram (the bot token is a secret and lives in the environment, never in the database)
    telegram_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64))
    telegram_categories: Mapped[list | None] = mapped_column(JSON)   # None = all categories
    telegram_last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    telegram_last_error: Mapped[str | None] = mapped_column(Text)
