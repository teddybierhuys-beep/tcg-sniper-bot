from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class UserSettings(TimestampMixin, Base):
    """App-wide preferences. There is exactly one row (id = 1)."""

    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), default="EUR", nullable=False)
    country: Mapped[str] = mapped_column(String(2), default="NL", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Amsterdam", nullable=False)
    theme: Mapped[str] = mapped_column(String(10), default="dark", nullable=False)
