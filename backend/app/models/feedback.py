"""Feedback that a business sends to the app owner (ideas, problems, questions)."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin
from app.models.workspace import TenantScoped


class Feedback(TenantScoped, TimestampMixin, Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(20), nullable=False)        # idea | problem | question | other
    message: Mapped[str] = mapped_column(Text, nullable=False)
    page: Mapped[str | None] = mapped_column(String(200))                 # where they were in the app
    # Set by the app owner
    status: Mapped[str] = mapped_column(String(20), default="new", server_default="new", nullable=False)  # new | planned | done
    reply: Mapped[str | None] = mapped_column(Text)                      # answer the business sees
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
