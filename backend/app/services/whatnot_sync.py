"""Whatnot Seller API: read the seller's orders and listings. Read-only, never changes anything on Whatnot.

API (developers.whatnot.com, checked 2026-12):
- Base URL https://api.whatnot.com/seller-api/rest/v2, header "Authorization: Bearer <token>".
- The seller makes a personal access token (starts with wn_pat_tk_) in the Whatnot developer dashboard,
  with the scopes read:orders and read:inventory. Only the account owner can make one.
- GET /orders (newest first), GET /orders/{id}/items, GET /products, GET /products/{id}/variants.
  Lists return {"data": [...], "next_cursor": ...}; limit is at most 50.
- Money is {"amount": "42.00", "currency": "EUR"} in major units.
- Rate limit: 10 requests per second per seller; 429 comes with Retry-After.
- Orders don't include Whatnot's fees, so fees are estimated with the rates in Settings
  (the same rates as the Whatnot calculator). The seller's payout statement is the truth.

Sales are booked against the app's own stock (registered purchases, oldest first), so profit uses the
real purchase price. A Whatnot product is matched to an app product by a saved link, or by an exactly
equal name; anything else waits on the page until the seller picks the product once.
"""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret
from app.models import (
    Product, PurchaseHistory, SaleRecord, WhatnotConnection, WhatnotItemState, WhatnotLink, WhatnotListing,
    WhatnotOrderItem,
)
from app.services import whatnot
from app.services.bootstrap import get_or_create_settings
from app.services.inventory import sold_quantity

log = logging.getLogger(__name__)

API_BASE = "https://api.whatnot.com/seller-api/rest/v2"
PAGE_SIZE = 50
MAX_PAGES = 40              # per list: at most 2,000 orders or products per run
FIRST_SYNC_DAYS = 90        # the first time, read the last three months of orders
RECHECK_DAYS = 14           # later runs re-read two weeks back, to catch cancellations
CURRENCY = "EUR"
OPEN_STATES = (WhatnotItemState.needs_link, WhatnotItemState.no_stock)

sync_lock = threading.Lock()   # one sync at a time: the scheduler and the "fetch now" button never overlap


class WhatnotApiError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class WhatnotClient:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None, base_url: str = API_BASE,
                 pause_seconds: float = 0.12):
        self._http = httpx.Client(base_url=base_url, timeout=20, transport=transport, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "LootTracker/1.0 (read-only)"})
        self._pause = pause_seconds   # stays well under 10 requests per second

    def close(self) -> None:
        self._http.close()

    def get(self, path: str, **params) -> dict:
        for attempt in range(4):
            if self._pause:
                time.sleep(self._pause)
            try:
                r = self._http.get(path, params={k: v for k, v in params.items() if v is not None})
            except httpx.HTTPError as e:
                raise WhatnotApiError("Whatnot is nu niet bereikbaar. De app probeert het later opnieuw.") from e
            if r.status_code == 429 and attempt < 3:
                try:
                    wait = float(r.headers.get("Retry-After", "2"))
                except ValueError:
                    wait = 2
                time.sleep(min(max(wait, 0), 10))
                continue
            if r.status_code == 401:
                raise WhatnotApiError("Whatnot accepteert de sleutel niet (verlopen, verwijderd of verkeerd gekopieerd). "
                                      "Maak een nieuwe sleutel en koppel opnieuw.", 401)
            if r.status_code == 403:
                raise WhatnotApiError("De sleutel mist een recht. Zet bij de sleutel 'read:orders' en 'read:inventory' aan.", 403)
            if r.status_code >= 400:
                raise WhatnotApiError(f"Whatnot gaf een fout ({r.status_code}). De app probeert het later opnieuw.", r.status_code)
            return r.json()
        raise WhatnotApiError("Whatnot vraagt om even te wachten (te veel verzoeken). De app probeert het later opnieuw.", 429)

    def pages(self, path: str, max_pages: int = MAX_PAGES):
        """Every item of a list endpoint, page by page (newest first)."""
        cursor = None
        for _ in range(max_pages):
            body = self.get(path, limit=PAGE_SIZE, cursor=cursor)
            yield from body.get("data") or []
            cursor = body.get("next_cursor")
            if not cursor or not body.get("data"):
                return


def make_client(token: str) -> WhatnotClient:
    return WhatnotClient(token)


# ---------- small helpers ----------
def cents(money: dict | None) -> int | None:
    if not money or money.get("amount") in (None, ""):
        return None
    try:
        return int((Decimal(str(money["amount"])) * 100).quantize(Decimal("1")))
    except (InvalidOperation, ValueError):
        return None


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def title_key(title: str) -> str:
    return "t:" + " ".join(title.lower().split())[:290]


def product_key(whatnot_product_id: str) -> str:
    return "p:" + whatnot_product_id


def connection(db: Session) -> WhatnotConnection | None:
    return db.scalar(select(WhatnotConnection).order_by(WhatnotConnection.id).limit(1))


def check_token(client: WhatnotClient) -> None:
    """Both rights are needed: read:orders (sales) and read:inventory (listings)."""
    for path, scope in (("/orders", "read:orders"), ("/products", "read:inventory")):
        try:
            client.get(path, limit=1)
        except WhatnotApiError as e:
            if e.status == 403:
                raise WhatnotApiError(f"De sleutel mist het recht '{scope}'. Pas de sleutel aan op Whatnot en probeer opnieuw.", 403) from e
            raise


# ---------- matching ----------
def _match_product(db: Session, whatnot_product_id: str | None, title: str) -> int | None:
    keys = [title_key(title)] + ([product_key(whatnot_product_id)] if whatnot_product_id else [])
    link = db.scalar(select(WhatnotLink).where(WhatnotLink.key.in_(keys)).order_by(WhatnotLink.key))  # "p:" before "t:"
    if link:
        return link.product_id
    same_name = db.scalars(select(Product.id).where(func.lower(Product.name) == title.strip().lower(),
                                                    Product.is_demo.is_(False))).all()
    return same_name[0] if len(same_name) == 1 else None


def set_link(db: Session, key: str, product_id: int) -> None:
    link = db.scalar(select(WhatnotLink).where(WhatnotLink.key == key))
    if link is None:
        db.add(WhatnotLink(key=key, product_id=product_id))
    else:
        link.product_id = product_id
    db.flush()


# ---------- booking a sale into the app's stock ----------
def _book(db: Session, item: WhatnotOrderItem, fees_settings: whatnot.WhatnotFees, packaging_cents: int) -> None:
    if item.currency != CURRENCY:
        item.state = WhatnotItemState.other_currency
        return
    product_id = _match_product(db, item.whatnot_product_id, item.title)
    item.product_id = product_id
    if product_id is None:
        item.state = WhatnotItemState.needs_link
        return
    lots = db.scalars(select(PurchaseHistory).where(PurchaseHistory.product_id == product_id, PurchaseHistory.is_demo.is_(False))
                      .order_by(PurchaseHistory.ordered_at, PurchaseHistory.id)).all()
    left = [(lot, lot.quantity - sold_quantity(db, lot.id)) for lot in lots]
    if sum(max(n, 0) for _, n in left) < item.quantity:
        item.state = WhatnotItemState.no_stock
        return
    need = item.quantity
    for lot, available in left:   # oldest purchase first
        if need <= 0:
            break
        take = min(available, need)
        if take <= 0:
            continue
        share = round(item.fees_cents * take / item.quantity)
        db.add(SaleRecord(lot_id=lot.id, quantity=take, sale_price_cents=item.unit_price_cents, platform="whatnot",
                          fees_cents=share, shipping_cost_cents=0, other_costs_cents=packaging_cents * take,
                          sold_at=item.ordered_at or datetime.now(timezone.utc),
                          reference=f"Whatnot {item.whatnot_order_id}"[:120], whatnot_item_id=item.whatnot_item_id,
                          notes="Automatisch uit Whatnot. Whatnot-kosten geschat met de tarieven uit Instellingen."))
        need -= take
    item.state = WhatnotItemState.booked
    db.flush()


def _unbook(db: Session, item: WhatnotOrderItem) -> None:
    db.execute(delete(SaleRecord).where(SaleRecord.whatnot_item_id == item.whatnot_item_id))


def retry_open_items(db: Session) -> int:
    """Try again to book sales that were waiting for a product link or for stock. Returns how many were booked."""
    settings = get_or_create_settings(db)
    fees, packaging = whatnot.fees_from_settings(settings), settings.packaging_cents
    booked = 0
    for item in db.scalars(select(WhatnotOrderItem).where(WhatnotOrderItem.state.in_(OPEN_STATES))
                           .order_by(WhatnotOrderItem.ordered_at, WhatnotOrderItem.id)).all():
        _book(db, item, fees, packaging)
        booked += item.state == WhatnotItemState.booked
    db.flush()
    return booked


# ---------- sync ----------
def _item_fees(unit_cents: int, quantity: int, fees: whatnot.WhatnotFees, items_in_order: int) -> int:
    """Same rates as the calculator; the fixed amount is per order, so it is shared by the order's items."""
    if unit_cents <= 0:
        return 0   # giveaway
    p = Decimal(unit_cents * quantity)
    pct = (Decimal(str(fees.commission_pct)) + Decimal(str(fees.processing_pct))) / 100
    return int((p * pct + Decimal(fees.processing_fixed_cents) / max(items_in_order, 1)).quantize(Decimal("1")))


def _sync_listings(db: Session, client: WhatnotClient, now: datetime) -> int:
    seen: set[int] = set()
    for p in client.pages("/products"):
        pid = str(p.get("id") or "")
        if not pid:
            continue
        title = (p.get("title") or "Zonder titel")[:300]
        for v in client.pages(f"/products/{pid}/variants"):
            vid = str(v.get("id") or "")
            row = db.scalar(select(WhatnotListing).where(WhatnotListing.whatnot_product_id == pid,
                                                         WhatnotListing.whatnot_variant_id == vid))
            if row is None:
                row = WhatnotListing(whatnot_product_id=pid, whatnot_variant_id=vid, title=title, synced_at=now)
                db.add(row)
            options = ", ".join(str(o.get("value")) for o in (v.get("selected_options") or []) if o.get("value"))
            row.title, row.variant = title, options[:200] or None
            row.sku = (v.get("sku") or None) and str(v["sku"])[:120]
            row.price_cents, row.currency = cents(v.get("price")), (v.get("price") or {}).get("currency")
            row.cost_cents = cents(p.get("cost_per_item"))
            row.available_quantity = int((v.get("inventory") or {}).get("available_quantity") or 0)
            row.url = (p.get("url") or None) and str(p["url"])[:500]
            row.synced_at = now
            db.flush()
            seen.add(row.id)
        # Remember which app product this is when the name matches exactly (the seller can change it later).
        if db.scalar(select(WhatnotLink.id).where(WhatnotLink.key == product_key(pid))) is None:
            match = _match_product(db, None, title)
            if match:
                set_link(db, product_key(pid), match)
    # Listings that are gone from Whatnot (sold out and removed, or deleted)
    stale = [r for r in db.scalars(select(WhatnotListing)).all() if r.id not in seen]
    for r in stale:
        db.delete(r)
    return len(seen)


def _sync_orders(db: Session, client: WhatnotClient, since: datetime, fees: whatnot.WhatnotFees, packaging: int) -> dict:
    new_sales = 0
    for order in client.pages("/orders"):
        created = _dt(order.get("created_at"))
        if created and created < since:
            break   # newest first: everything after this is older
        oid, status = str(order.get("id") or ""), order.get("status") or "pending"
        if not oid:
            continue
        known = db.scalars(select(WhatnotOrderItem).where(WhatnotOrderItem.whatnot_order_id == oid)).all()
        if known and all(i.order_status == status for i in known):
            continue   # nothing changed: no need to read the items again
        raw_items = list(client.pages(f"/orders/{oid}/items"))
        for raw in raw_items:
            iid = str(raw.get("id") or "")
            if not iid:
                continue
            item = db.scalar(select(WhatnotOrderItem).where(WhatnotOrderItem.whatnot_item_id == iid))
            price = raw.get("unit_price") or {}
            unit = cents(price) or 0
            qty = max(int(raw.get("quantity") or 1), 1)
            purchased = raw.get("purchased_item") or {}
            if item is None:
                item = WhatnotOrderItem(whatnot_item_id=iid, whatnot_order_id=oid, state=WhatnotItemState.waiting,
                                        title=(purchased.get("title") or "Whatnot-verkoop")[:300], quantity=qty,
                                        unit_price_cents=unit, currency=(price.get("currency") or CURRENCY)[:3].upper(),
                                        whatnot_product_id=(raw.get("product_id") and str(raw["product_id"])),
                                        fees_cents=_item_fees(unit, qty, fees, len(raw_items)), order_status=status)
                db.add(item)
            item.order_status, item.transaction_type = status, order.get("transaction_type")
            item.ordered_at, item.order_url = created, order.get("url")
            if status in ("cancelled", "failed"):
                if item.state == WhatnotItemState.booked:
                    _unbook(db, item)
                item.state = WhatnotItemState.cancelled
            elif status in ("pending_fulfillment", "completed"):
                if item.state in (WhatnotItemState.waiting, *OPEN_STATES):
                    _book(db, item, fees, packaging)
                    new_sales += item.state == WhatnotItemState.booked
            else:   # pending: not paid yet
                if item.state == WhatnotItemState.booked:
                    _unbook(db, item)
                item.state = WhatnotItemState.waiting
            db.flush()
    return {"new_sales": new_sales}


def sync(db: Session, client: WhatnotClient, now: datetime | None = None) -> dict:
    """Read listings and recent orders from Whatnot and book new sales. Raises WhatnotApiError."""
    now = now or datetime.now(timezone.utc)
    conn = connection(db)
    settings = get_or_create_settings(db)
    fees, packaging = whatnot.fees_from_settings(settings), settings.packaging_cents
    last = _aware(conn.last_sync_at) if conn else None
    since = (last - timedelta(days=RECHECK_DAYS)) if last else now - timedelta(days=FIRST_SYNC_DAYS)
    listings = _sync_listings(db, client, now)
    result = _sync_orders(db, client, since, fees, packaging)
    result["new_sales"] += retry_open_items(db)   # e.g. stock that was entered since the last run
    if conn:
        conn.last_sync_at, conn.last_error = now, None
    db.commit()
    return {"listings": listings, **result, **open_counts(db)}


def open_counts(db: Session) -> dict:
    rows = dict(db.execute(select(WhatnotOrderItem.state, func.count()).group_by(WhatnotOrderItem.state)).all())
    return {"needs_link": rows.get(WhatnotItemState.needs_link, 0), "no_stock": rows.get(WhatnotItemState.no_stock, 0)}


def run_sync(db: Session) -> dict | None:
    """Sync with the stored token. Records the error on the connection instead of raising. None when not connected."""
    conn = connection(db)
    if conn is None:
        return None
    if not sync_lock.acquire(blocking=False):
        return {"busy": True}
    try:
        token = decrypt_secret(conn.token_encrypted)
        if token is None:
            conn.last_error = "De opgeslagen sleutel kan niet meer gelezen worden. Koppel Whatnot opnieuw."
            db.commit()
            return {"error": conn.last_error}
        client = make_client(token)
        try:
            return sync(db, client)
        except WhatnotApiError as e:
            db.rollback()
            conn = connection(db)
            if conn:
                conn.last_error = str(e)
                db.commit()
            return {"error": str(e)}
        finally:
            client.close()
    finally:
        sync_lock.release()
