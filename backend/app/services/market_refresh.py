"""Fetch asking prices from eBay for one product and store them."""
from datetime import datetime, timezone
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.ebay_browse import EbayBrowseClient, upc_from_gtin
from app.database.tenancy import scoped
from app.models import MarketListingStats, MarketPriceKind, MarketSale, MatchConfidence, Product


def refresh_from_ebay(db: Session, product: Product, client: EbayBrowseClient) -> dict:
    """What eBay shows is the same for everyone: stored as shared data for a shared product, and only
    for the business itself when the product is their own."""
    gtin = product.gtin
    upc = upc_from_gtin(gtin)
    if upc:
        total, listings = client.search(upc=upc)
        confidence = MatchConfidence.verified
        how = "barcode (UPC) search"
    else:
        query = f"{product.name} {product.language}".strip()
        total, listings = client.search(query=query)
        confidence = MatchConfidence.keyword
        how = f"name search “{query}” (results need your verification)"
    with scoped(db, None):
        return _store(db, product, total, listings, confidence, how)


def _store(db: Session, product: Product, total: int, listings: list, confidence: MatchConfidence, how: str) -> dict:
    now = datetime.now(timezone.utc)
    stored = 0
    for li in listings:
        existing = db.scalar(select(MarketSale).where(MarketSale.source == "ebay_browse", MarketSale.external_id == li.item_id,
                                                      MarketSale.product_id == product.id))
        if existing:
            if existing.match_confidence != MatchConfidence.rejected:
                existing.price_cents, existing.observed_at = li.price_cents, now
            continue
        db.add(MarketSale(product_id=product.id, source="ebay_browse", kind=MarketPriceKind.asking, price_cents=li.price_cents,
                          shipping_cents=li.shipping_cents, currency=li.currency, condition=li.condition, country=li.country,
                          url=li.url, title=li.title, external_id=li.item_id, match_confidence=confidence, observed_at=now,
                          workspace_id=product.workspace_id))
        stored += 1
    prices = [li.price_cents for li in listings]
    db.add(MarketListingStats(product_id=product.id, source="ebay_browse", observed_at=now, listing_count=total,
                              lowest_cents=min(prices) if prices else None, highest_cents=max(prices) if prices else None,
                              median_cents=round(median(prices)) if prices else None, match_confidence=confidence,
                              workspace_id=product.workspace_id))
    db.commit()
    return {"method": how, "listings_found": total, "new_listings_stored": stored, "match_confidence": confidence.value}
