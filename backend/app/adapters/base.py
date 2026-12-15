"""Retailer adapter interface.

An adapter turns one product page (or API call) into an Observation. Adapters never log in,
never solve CAPTCHAs, never rotate identities and never add products to a cart.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.models import StockStatus


class AdapterError(Exception):
    """A scan failed. `retryable` tells the runner whether trying again later may help."""

    def __init__(self, message: str, retryable: bool = True, http_status: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.http_status = http_status


class BlockedError(AdapterError):
    """The shop refused us (robots.txt, bot protection, HTTP 403/429). Never worked around."""

    def __init__(self, message: str, http_status: int | None = None):
        super().__init__(message, retryable=False, http_status=http_status)


@dataclass
class Observation:
    stock_status: StockStatus
    price_cents: int | None = None
    currency: str = "EUR"
    title: str | None = None
    gtin: str | None = None
    sku: str | None = None
    http_status: int | None = None
    details: dict = field(default_factory=dict)


@dataclass
class AdapterInfo:
    key: str
    name: str
    method: str          # official_api | product_feed | public_page
    description: str
    requires: str        # what the shop must allow / provide


class RetailerAdapter(ABC):
    info: AdapterInfo

    @abstractmethod
    def check(self, url: str) -> Observation:
        """Fetch the current stock and price for one product URL."""
