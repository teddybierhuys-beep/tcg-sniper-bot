import enum
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.workspace import TenantScoped
from app.database.base import Base, TimestampMixin, utcnow


class PurchaseStatus(str, enum.Enum):
    detected = "detected"
    evaluating = "evaluating"            # checks ran; at least one blocking check failed
    ready_for_review = "ready_for_review"
    cart_prepared = "cart_prepared"      # user put it in the shop's cart themselves
    user_confirmed = "user_confirmed"    # user decided to buy
    ordered = "ordered"                  # user placed and paid the order on the shop's site
    failed = "failed"
    cancelled = "cancelled"


ACTIVE_STATUSES = (PurchaseStatus.detected, PurchaseStatus.evaluating, PurchaseStatus.ready_for_review,
                   PurchaseStatus.cart_prepared, PurchaseStatus.user_confirmed)
RESERVING_STATUSES = (PurchaseStatus.ready_for_review, PurchaseStatus.cart_prepared, PurchaseStatus.user_confirmed)


class PurchasePreparation(TenantScoped, TimestampMixin, Base):
    """A possible purchase going through the controlled workflow. The app never pays or orders."""

    __tablename__ = "purchase_preparations"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    acquisition_plan_id: Mapped[int | None] = mapped_column(ForeignKey("acquisition_plans.id", ondelete="SET NULL"), index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_cents: Mapped[int | None] = mapped_column(Integer)
    shipping_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_cents: Mapped[int | None] = mapped_column(Integer)
    expected_profit_cents: Mapped[int | None] = mapped_column(Integer)
    opportunity_score: Mapped[int | None] = mapped_column(Integer)
    product_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[PurchaseStatus] = mapped_column(Enum(PurchaseStatus, native_enum=False), default=PurchaseStatus.detected,
                                                   nullable=False, index=True)
    checks: Mapped[list | None] = mapped_column(JSON)          # result of the last verification
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ordered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    order_reference: Mapped[str | None] = mapped_column(String(120))
    status_note: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    product = relationship("Product")
    shop = relationship("Shop")


class PurchaseHistory(TenantScoped, Base):
    """An order the user actually placed (registered when a preparation is marked 'ordered')."""

    __tablename__ = "purchase_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    preparation_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_preparations.id", ondelete="SET NULL"), unique=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="SET NULL"), index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    shipping_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    order_reference: Mapped[str | None] = mapped_column(String(120))
    ordered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    location: Mapped[str | None] = mapped_column(String(120))   # where you keep it
    notes: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class PlanStatus(str, enum.Enum):
    draft = "draft"
    confirmed = "confirmed"      # turned into purchase preparations
    cancelled = "cancelled"


class AcquisitionPlan(TenantScoped, TimestampMixin, Base):
    __tablename__ = "acquisition_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    desired_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    strategy: Mapped[str] = mapped_column(String(20), default="cheapest", nullable=False)
    status: Mapped[PlanStatus] = mapped_column(Enum(PlanStatus, native_enum=False), default=PlanStatus.draft, nullable=False)
    summary: Mapped[dict | None] = mapped_column(JSON)   # totals, expected profit, excluded shops, warnings
    notes: Mapped[str | None] = mapped_column(Text)

    lines: Mapped[list["AcquisitionPlanLine"]] = relationship(back_populates="plan", cascade="all, delete-orphan")
    product = relationship("Product")


class AcquisitionPlanLine(TenantScoped, Base):
    __tablename__ = "acquisition_plan_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("acquisition_plans.id", ondelete="CASCADE"), index=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"))
    planned_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    confirmed_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    shipping_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    limit_quantity: Mapped[int | None] = mapped_column(Integer)
    limit_reason: Mapped[str | None] = mapped_column(String(300))

    plan: Mapped[AcquisitionPlan] = relationship(back_populates="lines")
    shop = relationship("Shop")


class SupplierStatus(str, enum.Enum):
    lead = "lead"                # found, not yet contacted
    contacted = "contacted"
    applied = "applied"          # business account requested
    approved = "approved"
    rejected = "rejected"


class SupplierLead(TenantScoped, TimestampMixin, Base):
    __tablename__ = "supplier_leads"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_supplier_leads_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    website: Mapped[str | None] = mapped_column(String(255))
    country: Mapped[str | None] = mapped_column(String(2))
    contact_email: Mapped[str | None] = mapped_column(String(200))
    contact_phone: Mapped[str | None] = mapped_column(String(60))
    business_requirements: Mapped[str | None] = mapped_column(Text)   # KvK, VAT number, shop, ...
    product_categories: Mapped[str | None] = mapped_column(String(300))
    minimum_order: Mapped[str | None] = mapped_column(String(200))
    shipping_conditions: Mapped[str | None] = mapped_column(Text)
    status: Mapped[SupplierStatus] = mapped_column(Enum(SupplierStatus, native_enum=False), default=SupplierStatus.lead, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # confirmed from official source
    source_url: Mapped[str | None] = mapped_column(String(500))      # where the information comes from
    last_verified_at: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)

    quotes: Mapped[list["SupplierQuote"]] = relationship(back_populates="supplier", cascade="all, delete-orphan")


class SupplierQuote(TenantScoped, TimestampMixin, Base):
    __tablename__ = "supplier_quotes"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("supplier_leads.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), index=True)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_quantity: Mapped[int | None] = mapped_column(Integer)
    shipping_cents: Mapped[int | None] = mapped_column(Integer)
    valid_until: Mapped[date | None] = mapped_column(Date)
    received_at: Mapped[date | None] = mapped_column(Date)
    resale_permitted: Mapped[bool | None] = mapped_column(Boolean)   # None = unknown
    notes: Mapped[str | None] = mapped_column(Text)

    supplier: Mapped[SupplierLead] = relationship(back_populates="quotes")


class BudgetScope(str, enum.Enum):
    set = "set"
    product = "product"
    shop = "shop"


class BudgetAllocation(TenantScoped, TimestampMixin, Base):
    """A spending limit for one set, product or shop (on top of the total budget)."""

    __tablename__ = "budget_allocations"

    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[BudgetScope] = mapped_column(Enum(BudgetScope, native_enum=False), nullable=False)
    scope_id: Mapped[int] = mapped_column(Integer, nullable=False)
    limit_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
