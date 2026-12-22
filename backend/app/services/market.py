"""Market statistics from stored observations. Only verified matches count.
Asking prices and completed sales are always kept apart."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean, median, pstdev

from sqlalchemy import and_, func, select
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


class MarketData:
    """The market figures of every product, read in a few queries. Pages that show all products use this
    instead of asking the database for each product separately."""

    def __init__(self, db: Session, days: int):
        since = datetime.now(timezone.utc) - timedelta(days=days)
        self.days = days
        self.sales: dict[int, list] = defaultdict(list)
        for r in db.execute(select(MarketSale.product_id, MarketSale.kind, MarketSale.price_cents, MarketSale.observed_at,
                                   MarketSale.source, MarketSale.is_demo)
                            .where(MarketSale.observed_at >= since, MarketSale.match_confidence == MatchConfidence.verified)):
            self.sales[r.product_id].append(r)
        newest = (select(MarketListingStats.product_id, func.max(MarketListingStats.observed_at).label("t"))
                  .group_by(MarketListingStats.product_id).subquery())
        self.latest_stats = {s.product_id: s for s in db.scalars(select(MarketListingStats).join(
            newest, and_(MarketListingStats.product_id == newest.c.product_id, MarketListingStats.observed_at == newest.c.t)))}
        self.stats: dict[int, list] = defaultdict(list)
        for s in db.scalars(select(MarketListingStats).where(
                MarketListingStats.observed_at >= since, MarketListingStats.match_confidence == MatchConfidence.verified)
                .order_by(MarketListingStats.observed_at)):
            self.stats[s.product_id].append(s)
        self.unverified = set(db.scalars(select(MarketSale.product_id).where(
            MarketSale.match_confidence == MatchConfidence.keyword).distinct()))


def aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def market_overview(db: Session, product_id: int, days: int = 30, include_demo: bool = True,
                    data: MarketData | None = None) -> dict:
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    if data is not None:
        rows = [r for r in data.sales.get(product_id, ()) if days >= data.days or aware(r.observed_at) >= since]
    else:
        rows = db.scalars(select(MarketSale).where(MarketSale.product_id == product_id, MarketSale.observed_at >= since,
                                                   MarketSale.match_confidence == MatchConfidence.verified)).all()
    if not include_demo:
        rows = [r for r in rows if not r.is_demo]
    sales = [r for r in rows if r.kind == MarketPriceKind.completed_sale]
    asks = [r for r in rows if r.kind == MarketPriceKind.asking]
    latest = max((r.observed_at for r in rows), default=None)
    if data is not None:
        stats, unverified = data.latest_stats.get(product_id), product_id in data.unverified
    else:
        stats = db.scalars(select(MarketListingStats).where(MarketListingStats.product_id == product_id)
                           .order_by(MarketListingStats.observed_at.desc()).limit(1)).first()
        unverified = db.scalar(select(MarketSale.id).where(MarketSale.product_id == product_id, MarketSale.match_confidence
                                                           == MatchConfidence.keyword).limit(1)) is not None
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
        "has_unverified": unverified,
        "includes_demo": any(r.is_demo for r in rows),
    }
