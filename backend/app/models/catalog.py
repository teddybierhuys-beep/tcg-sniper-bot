import enum
from datetime import date

from sqlalchemy import Boolean, Date, Enum, false, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class SetStatus(str, enum.Enum):
    announced = "announced"
    upcoming = "upcoming"
    released = "released"
    archived = "archived"


class PokemonSet(TimestampMixin, Base):
    __tablename__ = "sets"
    __table_args__ = (UniqueConstraint("code", "language", name="uq_sets_code_language"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False)  # e.g. EN, NL, DE, JP
    region: Mapped[str | None] = mapped_column(String(32))
    release_date: Mapped[date | None] = mapped_column(Date, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[SetStatus] = mapped_column(Enum(SetStatus, native_enum=False), default=SetStatus.upcoming)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    products: Mapped[list["Product"]] = relationship(back_populates="set")
    schedule: Mapped["ReleaseSchedule | None"] = relationship(  # noqa: F821
        back_populates="set", cascade="all, delete-orphan", uselist=False)


class ProductCategory(TimestampMixin, Base):
    """Booster box, ETB, booster bundle, ... plus any custom types the user adds."""

    __tablename__ = "product_categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("set_id", "name", "language", name="uq_products_set_name_language"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    set_id: Mapped[int | None] = mapped_column(ForeignKey("sets.id", ondelete="SET NULL"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("product_categories.id"), index=True)
    language: Mapped[str] = mapped_column(String(8), nullable=False)
    variant: Mapped[str | None] = mapped_column(String(80))
    image_url: Mapped[str | None] = mapped_column(String(500))
    release_date: Mapped[date | None] = mapped_column(Date)
    # All money is stored in whole euro cents to avoid rounding errors.
    target_price_cents: Mapped[int | None] = mapped_column(Integer)
    max_price_cents: Mapped[int | None] = mapped_column(Integer)
    expected_resale_cents: Mapped[int | None] = mapped_column(Integer)
    desired_quantity: Mapped[int | None] = mapped_column(Integer)
    max_quantity: Mapped[int | None] = mapped_column(Integer)
    priority: Mapped[int] = mapped_column(Integer, default=3, nullable=False)  # 1 (high) .. 5 (low)
    is_monitored: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # Chosen by the user in the Release Planner: switch monitoring on when the set's schedule activates.
    monitor_on_release: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    set: Mapped[PokemonSet | None] = relationship(back_populates="products")
    category: Mapped[ProductCategory | None] = relationship()
    identifiers: Mapped[list["ProductIdentifier"]] = relationship(back_populates="product", cascade="all, delete-orphan")
    watchlists: Mapped[list["ProductWatchlist"]] = relationship(  # noqa: F821
        back_populates="product", cascade="all, delete-orphan")


class ProductIdentifier(TimestampMixin, Base):
    """EAN/GTIN, official product code or a retailer's own SKU for a product."""

    __tablename__ = "product_identifiers"
    __table_args__ = (UniqueConstraint("kind", "value", "shop_id", name="uq_product_identifiers_kind_value_shop"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # ean, gtin, product_code, shop_sku
    value: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"))
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    product: Mapped[Product] = relationship(back_populates="identifiers")
