from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, false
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
    # Wrong passwords/codes in a row; at login_max_failures the account is locked until locked_until.
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Two-step verification: the authenticator key (encrypted with SECRET_KEY), whether it is on,
    # the last time step used (a code works only once) and hashes of the unused recovery codes (JSON).
    totp_secret: Mapped[str | None] = mapped_column(String(255))
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    totp_last_step: Mapped[int | None] = mapped_column(Integer)
    recovery_codes: Mapped[str | None] = mapped_column(Text)

    workspace = relationship("Workspace")

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    login_links: Mapped[list["LoginLink"]] = relationship(cascade="all, delete-orphan")
    terms_acceptances: Mapped[list["TermsAcceptance"]] = relationship(cascade="all, delete-orphan")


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


class TermsAcceptance(TenantScoped, Base):
    """Proof that a person agreed to the terms: who, when, which version and exactly which text.
    One row per person per version; rows are never changed."""

    __tablename__ = "terms_acceptances"
    __table_args__ = (UniqueConstraint("user_id", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    text_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # The person stated that they use the app for a business (asked from whoever owns the account).
    business_use: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
