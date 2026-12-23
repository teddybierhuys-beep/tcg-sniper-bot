"""Find a product by describing it (see services/product_search.py)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import ProductWatchlist, Shop
from app.services.discovery import page_name
from app.services.overview import latest_snapshots
from app.services.product_search import search

def as_utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)   # SQLite drops the time zone


router = APIRouter(prefix="/api/search", tags=["search"], dependencies=[Depends(get_current_user)])


@router.get("")
def search_products(q: str = Query(min_length=2, max_length=200), limit: int = Query(default=8, ge=1, le=50),
                    db: Session = Depends(get_db)) -> dict:
    found = search(db, q)
    hits, pages = found.products[:limit], found.pages[:5]
    shops: dict[int, list[dict]] = {}
    known: dict[int, list[dict]] = {}   # pages the app already checks for this product, not followed by this business
    if hits:
        latest = {(s.product_id, s.shop_id): s for s in latest_snapshots(db)}
        links = db.scalars(select(ProductWatchlist).options(selectinload(ProductWatchlist.shop)).where(
            ProductWatchlist.product_id.in_([h.item.id for h in hits]), ProductWatchlist.is_active)).all()
        for w in links:
            snap = latest.get((w.product_id, w.shop_id))
            shops.setdefault(w.product_id, []).append({
                "shop": w.shop.name, "url": w.product_url, "status": snap.stock_status.value if snap else None,
                "price_cents": snap.price_cents if snap else None,
                "seen_at": as_utc(snap.observed_at) if snap else None})
        followed = {(w.product_id, w.shop_id) for w in links}
        ids = {h.item.id for h in hits}
        names = dict(db.execute(select(Shop.id, Shop.name).where(Shop.is_demo.is_(False))).all())
        for (product_id, shop_id), snap in latest.items():
            if product_id in ids and shop_id in names and snap.product_url and (product_id, shop_id) not in followed:
                known.setdefault(product_id, []).append({"shop": names[shop_id], "url": snap.product_url})
    return {
        "understood": found.understood, "unknown": found.unknown, "missing": found.missing,
        "total": len(found.products),
        "products": [{
            "id": h.item.id, "name": h.item.name, "language": h.item.language, "variant": h.item.variant,
            "set_name": h.item.set.name if h.item.set else None,
            "category_name": h.item.category.name if h.item.category else None,
            "is_demo": h.item.is_demo, "strong": h.strong, "matched": h.matched, "shops": shops.get(h.item.id, []),
            "available": known.get(h.item.id, []),
        } for h in hits],
        "pages": [{"id": h.item[0].id, "url": h.item[0].url, "name": page_name(h.item[0].url), "shop": h.item[1],
                   "strong": h.strong} for h in pages],
    }
