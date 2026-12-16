from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    currency: str
    country: str
    timezone: str
    theme: str
    marketplace_fee_pct: float
    payment_fee_pct: float
    payment_fee_fixed_cents: int
    outbound_shipping_cents: int
    packaging_cents: int
    other_costs_cents: int
    tax_pct: float
    min_profit_cents: int
    min_margin_pct: float
    min_roi_pct: float
    whatnot_commission_pct: float
    whatnot_processing_pct: float
    whatnot_processing_fixed_cents: int


class SettingsUpdate(BaseModel):
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    timezone: str | None = Field(default=None, max_length=64)
    theme: Literal["dark", "light"] | None = None
    marketplace_fee_pct: float | None = Field(default=None, ge=0, le=100)
    payment_fee_pct: float | None = Field(default=None, ge=0, le=100)
    payment_fee_fixed_cents: int | None = Field(default=None, ge=0, le=100_000)
    outbound_shipping_cents: int | None = Field(default=None, ge=0, le=100_000)
    packaging_cents: int | None = Field(default=None, ge=0, le=100_000)
    other_costs_cents: int | None = Field(default=None, ge=0, le=1_000_000)
    tax_pct: float | None = Field(default=None, ge=0, le=100)
    min_profit_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    min_margin_pct: float | None = Field(default=None, ge=0, le=1000)
    min_roi_pct: float | None = Field(default=None, ge=0, le=10000)
    whatnot_commission_pct: float | None = Field(default=None, ge=0, le=100)
    whatnot_processing_pct: float | None = Field(default=None, ge=0, le=100)
    whatnot_processing_fixed_cents: int | None = Field(default=None, ge=0, le=100_000)
