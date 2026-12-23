"""eBay Browse API adapter: ACTIVE listings only (asking prices), never sold prices.

Needs a free eBay developer account (EBAY_CLIENT_ID / EBAY_CLIENT_SECRET). eBay's sold-item
data (Marketplace Insights API) is restricted to approved partners and is NOT used here.

Matching: the Browse API's gtin filter officially only supports UPC codes. Results found
with the gtin filter are stored as verified; results from a name search are stored as
"keyword" matches that do not count until you verify them.
"""
import base64
import logging
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)
API = "https://api.ebay.com"
SCOPE = "https://api.ebay.com/oauth/api_scope"


class EbayNotConfigured(Exception):
    pass


@dataclass
class Listing:
    item_id: str
    title: str
    price_cents: int
    currency: str
    condition: str | None
    url: str | None
    country: str | None
    shipping_cents: int | None


def ebay_configured() -> bool:
    cfg = get_settings()
    return bool(cfg.ebay_client_id and cfg.ebay_client_secret)


def upc_from_gtin(gtin14: str | None) -> str | None:
    """A GTIN-14 that starts with '00' is a 12-digit UPC."""
    return gtin14[2:] if gtin14 and gtin14.startswith("00") else None


class EbayBrowseClient:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        cfg = get_settings()
        if not ebay_configured():
            raise EbayNotConfigured("eBay is niet gekoppeld (EBAY_CLIENT_ID en EBAY_CLIENT_SECRET ontbreken).")
        self.marketplace = cfg.ebay_marketplace
        self._id, self._secret = cfg.ebay_client_id, cfg.ebay_client_secret
        self._http = httpx.Client(transport=transport, timeout=20)
        self._token: str | None = None
        self._token_expires = 0.0

    def close(self):
        self._http.close()

    def _auth(self) -> str:
        if self._token and time.time() < self._token_expires - 60:
            return self._token
        basic = base64.b64encode(f"{self._id}:{self._secret}".encode()).decode()
        r = self._http.post(f"{API}/identity/v1/oauth2/token", headers={"Authorization": f"Basic {basic}"},
                            data={"grant_type": "client_credentials", "scope": SCOPE})
        if r.status_code != 200:
            raise RuntimeError(f"Inloggen bij eBay lukt niet (HTTP {r.status_code}). Controleer de eBay-sleutels.")
        body = r.json()
        self._token, self._token_expires = body["access_token"], time.time() + int(body.get("expires_in", 7200))
        return self._token

    def search(self, *, upc: str | None = None, query: str | None = None, limit: int = 50) -> tuple[int, list[Listing]]:
        params = {"limit": str(limit), "filter": "conditions:{NEW}"}
        if upc:
            params["gtin"] = upc
        elif query:
            params["q"] = query
        else:
            raise ValueError("Er is een EAN of zoekwoord nodig.")
        r = self._http.get(f"{API}/buy/browse/v1/item_summary/search", params=params,
                           headers={"Authorization": f"Bearer {self._auth()}", "X-EBAY-C-MARKETPLACE-ID": self.marketplace})
        if r.status_code == 429:
            raise RuntimeError("eBay staat even geen nieuwe zoekopdrachten toe. Probeer het later opnieuw.")
        if r.status_code != 200:
            raise RuntimeError(f"Zoeken bij eBay is niet gelukt (HTTP {r.status_code}).")
        body = r.json()
        out = []
        for it in body.get("itemSummaries", []):
            price = it.get("price") or {}
            try:
                cents = round(float(price["value"]) * 100)
            except (KeyError, ValueError):
                continue
            ship = (it.get("shippingOptions") or [{}])[0].get("shippingCost") or {}
            out.append(Listing(item_id=it["itemId"], title=it.get("title", "")[:300], price_cents=cents,
                               currency=price.get("currency", "EUR"), condition=it.get("condition"),
                               url=it.get("itemWebUrl"), country=(it.get("itemLocation") or {}).get("country"),
                               shipping_cents=round(float(ship["value"]) * 100) if ship.get("value") else None))
        return int(body.get("total", len(out))), out
