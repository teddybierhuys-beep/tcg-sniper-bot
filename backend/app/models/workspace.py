"""Workspaces: one per business (customer). Every piece of business data belongs to exactly one.

Three kinds of tables (see app/database/tenancy.py):
- TenantScoped: everything a business enters or connects itself (purchases, stock, sales, deals,
  budget, watch lists, target prices, alerts, settings, Whatnot, team logins). Only visible inside
  that workspace.
- SharedOrOwn: the catalogue (sets, products, identifiers) and observations (stock, prices, market
  prices, scanner log). Rows without a workspace are shared with everyone: made by the app owner or
  by the scanner. Rows a customer adds carry their workspace_id and are only visible to them, so one
  customer can never see, or spoil, what another customer sees.
- The rest (shops, categories, discovered pages) is shared and only changed by the app owner.
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, false, text
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.database.base import Base, TimestampMixin


class Workspace(TimestampMixin, Base):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # The app owner's own business: never billed, may manage the shared catalogue and sees the
    # customer overview. Exactly one workspace has this (the first one).
    is_platform: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    # trial | basic | pro | max | free (pro = "Plus" on screen; free = never billed, e.g. the platform workspace or a friend)
    plan: Mapped[str] = mapped_column(String(20), default="trial", server_default="trial", nullable=False)
    # A smaller plan that was chosen: it starts with the next payment (services/billing.py).
    next_plan: Mapped[str | None] = mapped_column(String(20))
    # active | past_due | cancelled
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active", nullable=False)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Paid access lasts until this moment (extended by every paid month; kept after cancelling).
    paid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    billing_customer_id: Mapped[str | None] = mapped_column(String(64))
    billing_subscription_id: Mapped[str | None] = mapped_column(String(64))
    # The "first" payment that started the current plan: handled once, however often Mollie reports it.
    billing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # AI Analyst use this month ("2026-12") and how many questions were asked in it.
    ai_month: Mapped[str | None] = mapped_column(String(7))
    ai_questions_used: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Founder = one of the first businesses (launch offer). discount_pct is locked in when the
    # workspace is created and applies to every payment as long as the subscription runs.
    founder: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    discount_pct: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    # What the business pays in (EUR | GBP | USD) and how often (month | year); set when choosing a plan.
    currency: Mapped[str] = mapped_column(String(3), default="EUR", server_default="EUR", nullable=False)
    billing_interval: Mapped[str] = mapped_column(String(5), default="month", server_default="month", nullable=False)


class TenantScoped:
    """Mixin for tables whose rows belong to one workspace."""

    @declared_attr
    def workspace_id(cls) -> Mapped[int]:
        return mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False)


class SharedOrOwn:
    """Mixin for tables with shared rows (workspace_id NULL) and rows that belong to one workspace."""

    @declared_attr
    def workspace_id(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=True)

    @property
    def own(self) -> bool:
        """Added by one business, and only visible to that business."""
        return self.workspace_id is not None
