"""Market statistics from stored observations. Only verified matches count.
Asking prices and completed sales are always kept apart."""
from datetime import datetime, timedelta, timezone
from statistics import mean, median, pstdev

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MarketListingStats, MarketPriceKind, MarketSale, MatchConfidence


def _quantile(sorted_vals: list[int], q: float) -> int:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo, hi = int(pos), min(int(pos) + 1, len(sorted_vals) - 1)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo))


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def price_summary(prices: list[int]) -> dict | None:
    if not prices:
        return None
    s = sorted(prices)
    avg = mean(s)
    return {"count": len(s), "average_cents": round(avg), "median_cents": round(median(s)),
            "lowest_cents": s[0], "highest_cents": s[-1], "p25_cents": _quantile(s, 0.25), "p75_cents": _quantile(s, 0.75),
            "volatility_pct": round(pstdev(s) / avg * 100, 1) if len(s) > 1 and avg else None}


def market_overview(db: Session, product_id: int, days: int = 30, include_demo: bool = True) -> dict:
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    stmt = select(MarketSale).where(MarketSale.product_id == product_id, MarketSale.observed_at >= since,
                                    MarketSale.match_confidence == MatchConfidence.verified)
    if not include_demo:
        stmt = stmt.where(MarketSale.is_demo.is_(False))
    rows = db.scalars(stmt).all()
    sales = [r for r in rows if r.kind == MarketPriceKind.completed_sale]
    asks = [r for r in rows if r.kind == MarketPriceKind.asking]
    latest = max((r.observed_at for r in rows), default=None)
    stats = db.scalars(select(MarketListingStats).where(MarketListingStats.product_id == product_id)
                       .order_by(MarketListingStats.observed_at.desc()).limit(1)).first()
    unverified = db.scalar(select(MarketSale.id).where(MarketSale.product_id == product_id,
                                                       MarketSale.match_confidence == MatchConfidence.keyword).limit(1))
    return {
        "window_days": days,
        "completed_sales": price_summary([r.price_cents for r in sales]),
        "asking": price_summary([r.price_cents for r in asks]),
        "sources": sorted({r.source for r in rows}),
        "last_observation_at": _iso(latest),
        "latest_listing_stats": None if stats is None else {
            "source": stats.source, "observed_at": _iso(stats.observed_at), "listing_count": stats.listing_count,
            "lowest_cents": stats.lowest_cents, "highest_cents": stats.highest_cents, "median_cents": stats.median_cents,
            "match_confidence": stats.match_confidence.value},
        "has_unverified": unverified is not None,
        "includes_demo": any(r.is_demo for r in rows),
    }
