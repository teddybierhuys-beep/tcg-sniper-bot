"""Generic adapter for public product pages that publish schema.org Product data.

Many shops embed machine-readable product information (JSON-LD, as used by search engines)
with price and availability. Reading it is far more reliable than scraping page layout,
and it is exactly the information the shop chose to publish for automated readers.
"""
import json
import re
from decimal import Decimal, InvalidOperation

from app.adapters.base import AdapterError, AdapterInfo, Observation, RetailerAdapter
from app.models import StockStatus
from app.scanners.http import PoliteClient

_JSONLD = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)

AVAILABILITY = {
    "instock": StockStatus.in_stock, "instoreonly": StockStatus.in_stock, "limitedavailability": StockStatus.in_stock,
    "onlineonly": StockStatus.in_stock, "outofstock": StockStatus.out_of_stock, "soldout": StockStatus.out_of_stock,
    "discontinued": StockStatus.out_of_stock, "preorder": StockStatus.preorder, "presale": StockStatus.preorder,
    "backorder": StockStatus.preorder,
}


def _walk(node):
    if isinstance(node, list):
        for n in node:
            yield from _walk(n)
    elif isinstance(node, dict):
        yield node
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in node:
                yield from _walk(node[key])


def _is_product(node: dict) -> bool:
    t = node.get("@type")
    types = t if isinstance(t, list) else [t]
    return any(str(x).lower() in ("product", "productgroup") for x in types)


def _price_cents(value) -> int | None:
    if value is None:
        return None
    s = str(value).strip().replace("€", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return int((Decimal(s) * 100).quantize(Decimal("1")))
    except InvalidOperation:
        return None


def parse_product_jsonld(html: str) -> Observation:
    products = []
    for block in _JSONLD.findall(html):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        products += [n for n in _walk(data) if _is_product(n)]
    if not products:
        raise AdapterError("No schema.org product data on this page. This shop needs another method or manual checks.",
                           retryable=False)
    p = products[0]
    offers = p.get("offers") or {}
    offer_list = [o for o in _walk(offers) if isinstance(o, dict)]
    offer = next((o for o in offer_list if o.get("@type") in ("Offer", "AggregateOffer") or "price" in o or "lowPrice" in o),
                 offer_list[0] if offer_list else {})
    availability = str(offer.get("availability") or "").rsplit("/", 1)[-1].lower()
    status = AVAILABILITY.get(availability, StockStatus.unknown)
    price = _price_cents(offer.get("price") if offer.get("price") is not None else offer.get("lowPrice"))
    gtin = next((str(p[k]) for k in ("gtin13", "gtin", "gtin14", "gtin12", "gtin8", "ean") if p.get(k)), None)
    return Observation(stock_status=status, price_cents=price, currency=str(offer.get("priceCurrency") or "EUR")[:3],
                       title=p.get("name"), gtin=gtin, sku=str(p["sku"]) if p.get("sku") else None,
                       details={"availability_raw": availability or None})


class StructuredDataAdapter(RetailerAdapter):
    info = AdapterInfo(
        key="structured_data",
        name="Public product page (schema.org data)",
        method="public_page",
        description="Reads the price and availability a shop publishes in its product pages for search engines. "
                    "Obeys robots.txt, waits between requests and stops at any bot check.",
        requires="The shop's terms must allow automated reading of public pages, and the page must contain schema.org Product data.",
    )

    def __init__(self, client: PoliteClient):
        self.client = client

    def check(self, url: str) -> Observation:
        r = self.client.get(url)
        obs = parse_product_jsonld(r.text)
        obs.http_status = r.status_code
        return obs
