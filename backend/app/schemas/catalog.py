from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.models import ConnectionStatus, MonitoringMethod, ScheduleStatus, SetStatus, StockStatus

Lang = Field(min_length=2, max_length=8, pattern=r"^[A-Za-z-]+$")
Cents = Field(default=None, ge=0, le=10_000_000)


def _strip(v):
    return v.strip() if isinstance(v, str) else v


# ---------- Sets ----------
class SetIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    code: str = Field(min_length=1, max_length=32)
    language: str = Lang
    region: str | None = Field(default=None, max_length=32)
    release_date: date | None = None
    description: str | None = Field(default=None, max_length=5000)
    status: SetStatus = SetStatus.upcoming

    _s = field_validator("name", "code", "region", "description", mode="before")(_strip)

    @field_validator("code", "language")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()


class ScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    monitoring_start_at: datetime | None
    auto_activate: bool
    status: ScheduleStatus
    activated_at: datetime | None
    notify_days_before: int
    notes: str | None


class ScheduleIn(BaseModel):
    monitoring_start_at: datetime | None = None
    auto_activate: bool = True
    notify_days_before: int = Field(default=3, ge=0, le=60)
    notes: str | None = Field(default=None, max_length=2000)


class SetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    language: str
    region: str | None
    release_date: date | None
    description: str | None
    status: SetStatus
    is_demo: bool
    product_count: int = 0
    monitored_count: int = 0
    schedule: ScheduleOut | None = None
    created_at: datetime
    own: bool = False
    editable: bool = False


# ---------- Categories ----------
class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    _s = field_validator("name", mode="before")(_strip)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    is_builtin: bool


# ---------- Products ----------
class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    set_id: int | None = None
    category_id: int | None = None
    language: str = Lang
    variant: str | None = Field(default=None, max_length=80)
    image_url: HttpUrl | None = None
    release_date: date | None = None
    target_price_cents: int | None = Cents
    max_price_cents: int | None = Cents
    expected_resale_cents: int | None = Cents
    desired_quantity: int | None = Field(default=None, ge=0, le=100_000)
    max_quantity: int | None = Field(default=None, ge=0, le=100_000)
    priority: int = Field(default=3, ge=1, le=5)
    is_monitored: bool = False
    monitor_on_release: bool = False
    notes: str | None = Field(default=None, max_length=5000)
    ean: str | None = Field(default=None, max_length=20)
    product_code: str | None = Field(default=None, max_length=64)

    _s = field_validator("name", "variant", "notes", "ean", "product_code", mode="before")(_strip)

    @field_validator("language")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()

    @field_validator("variant", "ean", "product_code", "notes")
    @classmethod
    def empty_to_none(cls, v):
        return v or None

    @model_validator(mode="after")
    def check_ranges(self):
        if self.target_price_cents is not None and self.max_price_cents is not None \
                and self.max_price_cents < self.target_price_cents:
            raise ValueError("Maximum purchase price cannot be lower than the target price")
        if self.desired_quantity is not None and self.max_quantity is not None \
                and self.max_quantity < self.desired_quantity:
            raise ValueError("Maximum quantity cannot be lower than the desired quantity")
        return self


class ProductPatch(BaseModel):
    """Partial update: quick edits in the Release Planner, and a customer's own targets."""
    target_price_cents: int | None = Cents
    max_price_cents: int | None = Cents
    expected_resale_cents: int | None = Cents
    desired_quantity: int | None = Field(default=None, ge=0, le=100_000)
    notes: str | None = Field(default=None, max_length=5000)
    max_quantity: int | None = Field(default=None, ge=0, le=100_000)
    is_monitored: bool | None = None
    monitor_on_release: bool | None = None


class IdentifierIn(BaseModel):
    kind: Literal["gtin", "product_code", "shop_sku"]
    value: str = Field(min_length=1, max_length=64)
    shop_id: int | None = None
    verified: bool = False


class IdentifierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    value: str
    shop_id: int | None
    verified: bool
    own: bool = False


class WatchlistIn(BaseModel):
    shop_id: int
    product_url: HttpUrl | None = None
    is_active: bool = True
    max_per_order: int | None = Field(default=None, ge=1, le=10_000)
    notes: str | None = Field(default=None, max_length=2000)


class WatchlistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    shop_id: int
    shop_name: str
    shop_monitoring_method: MonitoringMethod
    product_url: str | None
    is_active: bool
    max_per_order: int | None
    notes: str | None
    last_check: dict | None = None


class ManualCheckIn(BaseModel):
    """A stock/price observation the user made by visiting the product page."""
    stock_status: StockStatus
    price_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    quantity: int | None = Field(default=None, ge=0)
    note: str | None = Field(default=None, max_length=500)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    set_id: int | None
    set_name: str | None = None
    set_code: str | None = None
    category_id: int | None
    category_name: str | None = None
    language: str
    variant: str | None
    image_url: str | None
    release_date: date | None
    target_price_cents: int | None
    max_price_cents: int | None
    expected_resale_cents: int | None
    desired_quantity: int | None
    max_quantity: int | None
    priority: int
    is_monitored: bool
    monitor_on_release: bool
    notes: str | None
    is_demo: bool
    ean: str | None = None
    product_code: str | None = None
    identifiers: list[IdentifierOut] = []
    watchlists: list[WatchlistOut] = []
    own: bool = False        # added by this business and only visible to it
    editable: bool = False   # this person may change the product itself (not just their own targets)


class MatchIn(BaseModel):
    gtin: str | None = None
    product_code: str | None = None
    set_code: str | None = None
    name: str | None = None
    language: str | None = None
    variant: str | None = None


# ---------- Shops ----------
class RestrictionIn(BaseModel):
    kind: Literal["max_per_order", "max_per_customer", "no_automation", "no_resale", "business_only", "other"]
    max_quantity: int | None = Field(default=None, ge=1)
    description: str | None = Field(default=None, max_length=2000)
    source_url: HttpUrl | None = None
    verified_at: datetime | None = None


class RestrictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    max_quantity: int | None
    description: str | None
    source_url: str | None
    verified_at: datetime | None


class ShopIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    website: HttpUrl
    country: str = Field(min_length=2, max_length=2)
    monitoring_method: MonitoringMethod = MonitoringMethod.manual
    connection_status: ConnectionStatus = ConnectionStatus.unverified
    terms_notes: str | None = Field(default=None, max_length=5000)
    terms_checked_at: datetime | None = None
    default_shipping_cents: int | None = Field(default=None, ge=0, le=100_000)
    free_shipping_from_cents: int | None = Field(default=None, ge=0, le=10_000_000)

    _s = field_validator("name", "terms_notes", mode="before")(_strip)

    @field_validator("country")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()


class ShopOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    website: str
    country: str
    adapter_key: str | None
    monitoring_method: MonitoringMethod
    connection_status: ConnectionStatus
    terms_notes: str | None
    terms_checked_at: datetime | None
    last_successful_scan_at: datetime | None
    last_error: str | None
    automation_permitted: bool = False
    scan_interval_minutes: int = 30
    default_shipping_cents: int | None = None
    free_shipping_from_cents: int | None = None
    is_demo: bool
    restrictions: list[RestrictionOut] = []
    watched_products: int = 0
