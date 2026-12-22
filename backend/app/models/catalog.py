import enum
from datetime import date

from sqlalchemy import Boolean, Date, Enum, false, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin
from app.models.workspace import SharedOrOwn, TenantScoped


def unique_shared_and_own(name: str, *columns: str) -> tuple:
    """Unique per business, and unique among the shared rows. Two rules, because in SQL a NULL
    workspace_id never equals another NULL."""
    shared = text("workspace_id IS NULL")
    return (UniqueConstraint("workspace_id", *columns, name=name),
            Index(name + "_shared", *columns, unique=True, sqlite_where=shared, postgresql_where=shared))


class SetStatus(str, enum.Enum):
    announced = "announced"
    upcoming = "upcoming"
    released = "released"
    archived = "archived"


class PokemonSet(SharedOrOwn, TimestampMixin, Base):
    __tablename__ = "sets"
    __table_args__ = unique_shared_and_own("uq_sets_code_language", "code", "language")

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


class ProductPlan(TenantScoped, TimestampMixin, Base):
    """What one business wants with a product: target prices, quantities and notes. Kept apart from
    the product, which several businesses can share."""

    __tablename__ = "product_plans"
    __table_args__ = (UniqueConstraint("workspace_id", "product_id", name="uq_product_plans_product"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False)
    # All money is stored in whole euro cents to avoid rounding errors.
    target_price_cents: Mapped[int | None] = mapped_column(Integer)
    max_price_cents: Mapped[int | None] = mapped_column(Integer)
    expected_resale_cents: Mapped[int | None] = mapped_column(Integer)
    desired_quantity: Mapped[int | None] = mapped_column(Integer)
    max_quantity: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)


PLAN_FIELDS = ("target_price_cents", "max_price_cents", "expected_resale_cents", "desired_quantity", "max_quantity",
               "notes")


def plan_property(field: str) -> property:
    """A Product attribute that lives in the current business's ProductPlan."""
    from app.database import plans   # no import at the top: that module needs these models

    def get(self):
        return plans.read(self, field)

    def put(self, value):
        plans.write(self, field, value)
    return property(get, put)


class Product(SharedOrOwn, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = unique_shared_and_own("uq_products_set_name_language", "set_id", "name", "language")

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    set_id: Mapped[int | None] = mapped_column(ForeignKey("sets.id", ondelete="SET NULL"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("product_categories.id"), index=True)
    language: Mapped[str] = mapped_column(String(8), nullable=False)
    variant: Mapped[str | None] = mapped_column(String(80))
    image_url: Mapped[str | None] = mapped_column(String(500))
    release_date: Mapped[date | None] = mapped_column(Date)
    priority: Mapped[int] = mapped_column(Integer, default=3, nullable=False)  # 1 (high) .. 5 (low)
    is_monitored: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # Chosen by the user in the Release Planner: switch monitoring on when the set's schedule activates.
    monitor_on_release: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    # Each business's own targets (see ProductPlan): reading or setting these always means the
    # business the database session is scoped to. Not usable in a query's WHERE.
    target_price_cents = plan_property("target_price_cents")
    max_price_cents = plan_property("max_price_cents")
    expected_resale_cents = plan_property("expected_resale_cents")
    desired_quantity = plan_property("desired_quantity")
    max_quantity = plan_property("max_quantity")
    notes = plan_property("notes")

    @property
    def gtin(self) -> str | None:
        """The product's own EAN: not one that another business noted for a shared product."""
        return next((i.value for i in self.identifiers
                     if i.kind == "gtin" and i.shop_id is None and i.workspace_id == self.workspace_id), None)

    set: Mapped[PokemonSet | None] = relationship(back_populates="products")
    category: Mapped[ProductCategory | None] = relationship()
    identifiers: Mapped[list["ProductIdentifier"]] = relationship(back_populates="product", cascade="all, delete-orphan")
    watchlists: Mapped[list["ProductWatchlist"]] = relationship(  # noqa: F821
        back_populates="product", cascade="all, delete-orphan")


class ProductIdentifier(SharedOrOwn, TimestampMixin, Base):
    """EAN/GTIN, official product code or a retailer's own SKU for a product."""

    __tablename__ = "product_identifiers"
    __table_args__ = unique_shared_and_own("uq_product_identifiers_kind_value_shop", "kind", "value", "shop_id")

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # ean, gtin, product_code, shop_sku
    value: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"))
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    product: Mapped[Product] = relationship(back_populates="identifiers")
