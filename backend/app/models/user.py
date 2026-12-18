from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.workspace import TenantScoped
from app.database.base import Base, TimestampMixin


class User(TenantScoped, TimestampMixin, Base):
    """A person who logs in. Accounts in one workspace share that business's data; the workspace's
    owner can add or remove the others."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    # Login e-mail (accounts made via sign-up); used for "wachtwoord vergeten". Unique across the app.
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    # Simple mode: a short menu with only the everyday pages.
    simple_mode: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    # Personal Telegram chat: this person also receives the shop alerts.
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64))

    workspace = relationship("Workspace")

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    login_links: Mapped[list["LoginLink"]] = relationship(cascade="all, delete-orphan")


class UserSession(Base):
    """A login session. Only the hash of the session token is stored."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    user: Mapped[User] = relationship(back_populates="sessions")


class LoginLink(Base):
    """A one-time link with which a person chooses their own password (new login or forgotten password).
    Only the hash of the code is stored; the link stops working once used or after it expires."""

    __tablename__ = "login_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
