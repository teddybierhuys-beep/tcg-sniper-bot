"""Where a business sells (Whatnot, Cardmarket, eBay, Vinted, own web shop, ...) and what each costs.

The percentages are the business's own settings: platforms change their fees, so the app starts
from rough defaults and the seller corrects them from their own payout statements."""
from sqlalchemy import Boolean, Integer, Numeric, String, Text, UniqueConstraint, text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin
from app.models.workspace import TenantScoped


class SalesPlatform(TenantScoped, TimestampMixin, Base):
    __tablename__ = "sales_platforms"
    __table_args__ = (UniqueConstraint("workspace_id", "key", name="uq_sales_platforms_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(40), nullable=False)        # whatnot, cardmarket, ebay, vinted, own_shop, ...
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    # Commission on the item price
    commission_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=0, server_default=text("0"), nullable=False)
    # Payment processing on what the buyer pays (item + shipping), plus a fixed amount per order
    payment_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=0, server_default=text("0"), nullable=False)
    fixed_fee_cents: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    # Maximum commission per item (e.g. a platform cap); None = no cap
    commission_cap_cents: Mapped[int | None] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
