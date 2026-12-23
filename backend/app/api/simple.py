"""Simple mode: everything a seller needs on one screen.

- What is in stock right now (with a direct link to the shop page)
- New Pokémon product pages that appeared at a shop
- Recording a purchase from a supplier, and a sale on Whatnot
- A Whatnot profit calculator
- One-step Intertoys setup

This app never orders or pays: alerts and links only. Buying is done by hand, within the shop's limits.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import get_or_404
from app.api.deps import get_current_user, require_platform_admin
from app.core.config import get_settings
from app.database.session import get_db
from app.models import (
    ConnectionStatus, DiscoveredPage, MonitoringMethod, Notification, Product, ProductWatchlist, PurchaseHistory,
    SaleRecord, Shop, StockSnapshot, StockStatus, User,
)
from app.scanners.runner import release_boost_active, scanner_state
from app.services import following, plans, telegram, whatnot, whatnot_sync
from app.services.bootstrap import get_or_create_settings
from app.services.discovery import page_name
from app.services.inventory import InventoryError, sold_quantity, unit_cost, validate_sale_quantity
from app.services.known_shops import INTERTOYS_NOTES, INTERTOYS_SITEMAP

router = APIRouter(prefix="/api/simple", tags=["simple"])
INTERTOYS = "Intertoys"


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def _intertoys(db: Session) -> Shop | None:
    return db.scalar(select(Shop).where(func.lower(Shop.name) == INTERTOYS.lower(), Shop.is_demo.is_(False)))


def _release_until(db: Session, now: datetime) -> str | None:
    until = get_or_create_settings(db).release_boost_until
    until = until.replace(tzinfo=timezone.utc) if until and until.tzinfo is None else until
    return _iso(until) if until and until > now else None


def _intertoys_state(db: Session) -> dict:
    shop = _intertoys(db)
    if shop is None:
        return {"exists": False, "ready": False, "explanation": "Intertoys is nog niet ingesteld."}
    state, why = scanner_state(shop)
    watched = db.scalar(select(func.count(ProductWatchlist.id)).where(
        ProductWatchlist.shop_id == shop.id, ProductWatchlist.is_active, ProductWatchlist.product_url.is_not(None))) or 0
    now = datetime.now(timezone.utc)
    return {"exists": True, "shop_id": shop.id, "ready": state in ("active", "waiting"), "state": state,
            "explanation": why, "watched": watched, "sitemap": bool(shop.sitemap_url),
            "interval_minutes": shop.scan_interval_minutes,
            "release_boost": release_boost_active(db, shop, now),
            "release_mode_until": _release_until(db, now),
            "release_interval_minutes": get_settings().scanner_release_interval_minutes,
            "last_check_at": _iso(shop.last_successful_scan_at), "last_error": shop.last_error,
            "terms_checked_at": _iso(shop.terms_checked_at)}


def _latest_in_stock(db: Session) -> list[dict]:
    rows = db.execute(select(ProductWatchlist, Product, Shop).join(Product, Product.id == ProductWatchlist.product_id)
                      .join(Shop, Shop.id == ProductWatchlist.shop_id)
                      .where(ProductWatchlist.is_active, Product.is_monitored)).all()
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    out = []
    for w, p, s in rows:
        last = db.scalar(select(StockSnapshot).where(StockSnapshot.product_id == p.id, StockSnapshot.shop_id == s.id)
                         .order_by(StockSnapshot.observed_at.desc()).limit(1))
        if last is None or last.stock_status not in (StockStatus.in_stock, StockStatus.preorder):
            continue
        seen = last.observed_at if last.observed_at.tzinfo else last.observed_at.replace(tzinfo=timezone.utc)
        if seen < since:
            continue
        out.append({"product_id": p.id, "product": p.name, "shop": s.name, "url": w.product_url,
                    "status": last.stock_status.value, "price_cents": last.price_cents,
                    "max_per_order": w.max_per_order, "seen_at": _iso(seen), "is_demo": last.is_demo or p.is_demo})
    return sorted(out, key=lambda x: x["seen_at"], reverse=True)


def _stock(db: Session, fees: whatnot.WhatnotFees, packaging: int) -> list[dict]:
    out = []
    for lot in db.scalars(select(PurchaseHistory).order_by(PurchaseHistory.ordered_at.desc())).all():
        remaining = lot.quantity - sold_quantity(db, lot.id)
        if remaining <= 0:
            continue
        product = db.get(Product, lot.product_id)
        cost = round(unit_cost(lot))
        calc = whatnot.calculate(cost, product.expected_resale_cents or cost, fees, packaging)
        out.append({"lot_id": lot.id, "product": product.name, "remaining": remaining, "unit_cost_cents": cost,
                    "break_even_cents": calc["break_even_cents"], "expected_price_cents": product.expected_resale_cents,
                    "expected_profit_cents": calc["profit_cents"] if product.expected_resale_cents else None,
                    "supplier": lot.order_reference, "location": lot.location, "is_demo": lot.is_demo})
    return out


@router.get("/home")
def home(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_or_create_settings(db)
    fees = whatnot.fees_from_settings(settings)
    watched_urls = set(db.scalars(select(ProductWatchlist.product_url).where(ProductWatchlist.product_url.is_not(None))).all())
    pages = db.execute(select(DiscoveredPage, Shop.name).join(Shop, Shop.id == DiscoveredPage.shop_id)
                       .order_by(DiscoveredPage.first_seen_at.desc()).limit(40)).all()
    new_pages = [{"id": d.id, "url": d.url, "name": page_name(d.url), "shop": sn, "first_seen_at": _iso(d.first_seen_at)}
                 for d, sn in pages if d.url not in watched_urls][:12]
    alerts = db.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(8)).all()
    stock = _stock(db, fees, settings.packaging_cents)
    return {
        "in_stock": _latest_in_stock(db),
        "new_pages": new_pages,
        "alerts": [{"id": n.id, "title": n.title, "body": n.body, "url": n.url, "category": n.category,
                    "created_at": _iso(n.created_at), "is_demo": n.is_demo} for n in alerts],
        "stock": stock,
        "stock_units": sum(x["remaining"] for x in stock),
        "stock_cost_cents": sum(x["remaining"] * x["unit_cost_cents"] for x in stock),
        "intertoys": _intertoys_state(db),
        "telegram": {"bot_configured": telegram.configured(), "my_chat_id": user.telegram_chat_id},
        "whatnot_fees": {"commission_pct": fees.commission_pct, "processing_pct": fees.processing_pct,
                         "processing_fixed_cents": fees.processing_fixed_cents},
        "packaging_cents": settings.packaging_cents,
        "products": [{"id": p.id, "name": p.name} for p in db.scalars(
            select(Product).where(Product.is_demo.is_(False)).order_by(Product.name)).all()],
    }


# ---------- Whatnot ----------
class CalcIn(BaseModel):
    buy_price_cents: int = Field(ge=0, le=10_000_000)
    sale_price_cents: int = Field(ge=0, le=10_000_000)
    packaging_cents: int | None = Field(default=None, ge=0, le=100_000)


@router.post("/whatnot-calc", dependencies=[Depends(get_current_user)])
def whatnot_calc(body: CalcIn, db: Session = Depends(get_db)):
    s = get_or_create_settings(db)
    packaging = s.packaging_cents if body.packaging_cents is None else body.packaging_cents
    return whatnot.calculate(body.buy_price_cents, body.sale_price_cents, whatnot.fees_from_settings(s), packaging)


class PurchaseIn(BaseModel):
    product_id: int | None = None
    product_name: str | None = Field(default=None, min_length=2, max_length=200)
    language: str = Field(default="EN", pattern=r"^[A-Z]{2,3}$")
    quantity: int = Field(ge=1, le=10_000)
    unit_price_cents: int = Field(ge=0, le=10_000_000)
    shipping_cents: int = Field(default=0, ge=0, le=1_000_000)
    supplier: str | None = Field(default=None, max_length=120)
    expected_price_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    location: str | None = Field(default=None, max_length=120)


def _product_by_name(db: Session, name: str, language: str) -> Product:
    name = name.strip()
    p = db.scalar(select(Product).where(func.lower(Product.name) == name.lower(), Product.language == language,
                                        Product.is_demo.is_(False)))
    if p is None:
        p = Product(name=name, language=language)
        db.add(p)
        db.flush()
    return p


@router.post("/purchase", status_code=201, dependencies=[Depends(get_current_user)])
def record_purchase(body: PurchaseIn, db: Session = Depends(get_db)):
    """Stock bought from a supplier (or anywhere else) goes straight into inventory."""
    if body.product_id:
        product = get_or_404(db, Product, body.product_id, "Product")
    elif body.product_name:
        product = _product_by_name(db, body.product_name, body.language)
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Kies een product of typ de naam.")
    if body.expected_price_cents is not None:
        product.expected_resale_cents = body.expected_price_cents
    lot = PurchaseHistory(product_id=product.id, quantity=body.quantity, unit_price_cents=body.unit_price_cents,
                          shipping_cents=body.shipping_cents,
                          total_cents=body.unit_price_cents * body.quantity + body.shipping_cents,
                          order_reference=body.supplier, location=body.location,
                          notes=f"Leverancier: {body.supplier}" if body.supplier else None, is_demo=product.is_demo)
    db.add(lot)
    db.flush()
    whatnot_sync.retry_open_items(db)   # Whatnot sales that were waiting for this stock
    db.commit()
    return {"lot_id": lot.id, "product_id": product.id, "product": product.name}


class SaleIn(BaseModel):
    lot_id: int
    quantity: int = Field(default=1, ge=1, le=10_000)
    sale_price_cents: int = Field(ge=0, le=10_000_000)   # per item, what the buyer paid (without shipping)
    packaging_cents: int | None = Field(default=None, ge=0, le=100_000)  # per item
    show: str | None = Field(default=None, max_length=120)


@router.post("/sale", status_code=201, dependencies=[Depends(get_current_user)])
def record_sale(body: SaleIn, db: Session = Depends(get_db)):
    """A Whatnot sale: Whatnot fees are calculated (each item counted as its own order)."""
    lot = get_or_404(db, PurchaseHistory, body.lot_id, "Voorraadregel")
    try:
        validate_sale_quantity(db, lot, body.quantity)
    except InventoryError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    s = get_or_create_settings(db)
    packaging = s.packaging_cents if body.packaging_cents is None else body.packaging_cents
    fees = whatnot.sale_fees(body.sale_price_cents, whatnot.fees_from_settings(s)) * body.quantity
    sale = SaleRecord(lot_id=lot.id, quantity=body.quantity, sale_price_cents=body.sale_price_cents, platform="whatnot",
                      fees_cents=fees, shipping_cost_cents=0, other_costs_cents=packaging * body.quantity,
                      reference=body.show, is_demo=lot.is_demo,
                      notes="Whatnot-kosten berekend met jouw tarieven")
    db.add(sale)
    db.commit()
    profit = body.sale_price_cents * body.quantity - fees - packaging * body.quantity - round(unit_cost(lot) * body.quantity)
    return {"sale_id": sale.id, "fees_cents": fees, "profit_cents": profit}


# ---------- Intertoys ----------
class IntertoysSetupIn(BaseModel):
    terms_checked: bool = False   # "I read Intertoys' terms and they allow this"


@router.post("/intertoys/setup", dependencies=[Depends(require_platform_admin)])
def setup_intertoys(body: IntertoysSetupIn, db: Session = Depends(get_db)):
    """Create or update the Intertoys shop for fast automatic checks. Automatic reading only
    starts once the person confirms they checked Intertoys' terms."""
    shop = _intertoys(db)
    if shop is None:
        shop = Shop(name=INTERTOYS, website="https://www.intertoys.nl", country="NL")
        db.add(shop)
    if shop.connection_status == ConnectionStatus.unsupported:
        raise HTTPException(status.HTTP_409_CONFLICT, "Bij Winkels staat dat Intertoys automatisch controleren niet toestaat.")
    shop.sitemap_url = shop.sitemap_url or INTERTOYS_SITEMAP
    shop.terms_notes = INTERTOYS_NOTES
    shop.adapter_key = "structured_data"
    shop.monitoring_method = MonitoringMethod.public_page
    shop.scan_interval_minutes = get_settings().scanner_min_interval_minutes
    if body.terms_checked:
        following.allow_automatic(shop)
    db.commit()
    return _intertoys_state(db)


class ReleaseModeIn(BaseModel):
    days: int = Field(ge=0, le=7)   # 0 switches it off


@router.post("/release-mode")
def release_mode(body: ReleaseModeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """New set coming out: check every shop every few minutes for the next few days (Plus and Max)."""
    if body.days:
        plans.require_feature(user.workspace, "release_mode")
    s = get_or_create_settings(db)
    s.release_boost_until = datetime.now(timezone.utc) + timedelta(days=body.days) if body.days else None
    for shop in db.scalars(select(Shop)).all():
        shop.next_scan_at = None  # apply the new pace from the next tick
    db.commit()
    return _intertoys_state(db) | {"release_mode_until": _release_until(db, datetime.now(timezone.utc))}


class WatchIn(BaseModel):
    url: str = Field(min_length=10, max_length=2000)
    product_id: int | None = None   # follow this product; otherwise it is found or made by name
    name: str | None = Field(default=None, min_length=2, max_length=200)
    language: str | None = Field(default=None, pattern=r"^[A-Z]{2,3}$")
    max_per_order: int | None = Field(default=None, ge=1, le=1000)
    expected_price_cents: int | None = Field(default=None, ge=0, le=10_000_000)


@router.post("/watch", status_code=201)
def watch_page(body: WatchIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Watch a product page (pasted link or a newly discovered page): its shop is found from the link."""
    url = following.clean_link(body.url)
    if url is None or len(url) > following.MAX_URL:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Dit is geen geldige link van een productpagina.")
    shop = following.shop_for(db, url)
    if shop is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Deze winkel staat nog niet in de app. Kijk bij Winkels welke er wel in staan.")
    state, explanation = following.shop_state(shop)

    def result(product: Product, already: bool = False, replaced: bool = False) -> dict:
        return {"product_id": product.id, "product": product.name, "shop": shop.name, "already": already,
                "replaced": replaced, "state": state, "explanation": explanation}

    def check_room() -> None:
        active = db.scalar(select(func.count(ProductWatchlist.id)).where(ProductWatchlist.is_active)) or 0
        plans.check_room(user.workspace, "watches", active)

    known = select(ProductWatchlist).where(ProductWatchlist.product_url.in_({url, body.url}))
    if body.product_id:
        known = known.where(ProductWatchlist.product_id == body.product_id)
    existing = db.scalar(known.order_by(ProductWatchlist.is_active.desc()).limit(1))
    if existing:
        if not existing.is_active:
            check_room()
        product = db.get(Product, existing.product_id)
        product.is_monitored = existing.is_active = True
        db.commit()
        return result(product, already=True)
    if body.product_id:
        product = get_or_404(db, Product, body.product_id, "Product")
    else:
        name = body.name or following.product_name(url)
        if not name:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Typ de naam van het product, die staat niet in de link.")
        product = _product_by_name(db, name, body.language or following.card_language(name))
    watch = db.scalar(select(ProductWatchlist).where(ProductWatchlist.product_id == product.id,
                                                     ProductWatchlist.shop_id == shop.id))
    if watch is None or not watch.is_active:
        check_room()
    product.is_monitored = True
    if body.expected_price_cents is not None:
        product.expected_resale_cents = body.expected_price_cents
    replaced = bool(watch and watch.is_active and watch.product_url)
    if watch is None:
        watch = ProductWatchlist(product_id=product.id, shop_id=shop.id)
        db.add(watch)
    watch.product_url, watch.is_active, watch.last_checked_at = url, True, None
    if body.max_per_order:
        watch.max_per_order = body.max_per_order
    shop.next_scan_at = None  # check it at the next tick
    db.commit()
    return result(product, replaced=replaced)
