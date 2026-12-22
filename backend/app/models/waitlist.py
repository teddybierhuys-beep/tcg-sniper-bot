"""The public waiting list before launch. Not tied to a workspace: these people have no account yet.

Everyone gets a personal referral code. People who sign up through that code move the referrer up
the list and earn free months once the referrer creates an account (see app/services/waitlist.py)."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class WaitlistEntry(TimestampMixin, Base):
    __tablename__ = "waitlist_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)   # stored lower-case
    code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    referred_by_id: Mapped[int | None] = mapped_column(ForeignKey("waitlist_entries.id", ondelete="SET NULL"), index=True)
    language: Mapped[str] = mapped_column(String(2), default="nl", server_default="nl", nullable=False)
    country: Mapped[str | None] = mapped_column(String(2))
    platforms: Mapped[str | None] = mapped_column(String(200))        # comma-separated keys: whatnot,ebay,...
    monthly_sales: Mapped[str | None] = mapped_column(String(20))     # bucket: lt500 | 500-2000 | 2000-10000 | gt10000
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Clicked the link in the confirmation e-mail: proof that the address is really theirs.
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    converted_workspace_id: Mapped[int | None] = mapped_column(ForeignKey("workspaces.id", ondelete="SET NULL"))
    bonus_days_granted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
