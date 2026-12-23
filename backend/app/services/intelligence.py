"""Restock Intelligence and Market Saturation Detector.

Both work only from data in the database (stock snapshots, recorded market sales and listing
counts). They describe patterns; they do not predict with certainty. Every result says how
much data it is based on, and nothing is shown when there is too little.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone
from itertools import groupby
from statistics import median
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.nl import nl
from app.models import (
    MarketListingStats, MarketPriceKind, MarketSale, MatchConfidence, Product, PurchaseHistory, SaleRecord, Shop,
    StockSnapshot, StockStatus,
)
from app.services.market import MarketData

AMS = ZoneInfo("Europe/Amsterdam")
WEEKDAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MIN_RESTOCKS_FOR_PATTERN = 3
RESTOCK_WINDOW_DAYS = 120   # older restocks say little about today, and reading them all makes the page slow


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt):
    return _aware(dt).isoformat() if dt else None


# ---------- restock intelligence ----------
def restock_pair(snaps: list) -> dict:
    """Analyse the snapshot history of one product at one shop (snapshots sorted by time)."""
    known = [s for s in snaps if s.stock_status != StockStatus.unknown]
    restocks: list[datetime] = []
    in_stock_minutes: list[float] = []
    started: datetime | None = None
    prev = None
    for s in known:
        t = _aware(s.observed_at)
        if s.stock_status == StockStatus.in_stock:
            if prev is not None and prev.stock_status in (StockStatus.out_of_stock, StockStatus.preorder):
                restocks.append(t)
            if started is None and (prev is None or prev.stock_status != StockStatus.in_stock):
                started = t
        else:
            if started is not None:
                in_stock_minutes.append((t - started).total_seconds() / 60)
                started = None
        prev = s
    gaps = [(_aware(b.observed_at) - _aware(a.observed_at)).total_seconds() / 60 for a, b in zip(snaps, snaps[1:])]
    result = {
        "observations": len(snaps), "first_observed_at": _iso(snaps[0].observed_at) if snaps else None,
        "current_status": known[-1].stock_status.value if known else "unknown",
        "restock_count": len(restocks), "last_restock_at": _iso(restocks[-1]) if restocks else None,
        "median_check_interval_minutes": round(median(gaps)) if gaps else None,
        "avg_days_between_restocks": None, "typical_weekday": None, "typical_hour": None,
        "avg_in_stock_minutes": round(sum(in_stock_minutes) / len(in_stock_minutes)) if in_stock_minutes else None,
        "sold_out_periods": len(in_stock_minutes), "next_restock_estimate": None, "confidence": "none",
        "is_demo": any(s.is_demo for s in snaps),
    }
    if len(restocks) >= 2:
        intervals = [(b - a).total_seconds() / 86400 for a, b in zip(restocks, restocks[1:])]
        result["avg_days_between_restocks"] = round(sum(intervals) / len(intervals), 1)
    if len(restocks) >= MIN_RESTOCKS_FOR_PATTERN:
        local = [r.astimezone(AMS) for r in restocks]
        day, day_n = Counter(t.weekday() for t in local).most_common(1)[0]
        hour, hour_n = Counter(t.hour for t in local).most_common(1)[0]
        result["typical_weekday"] = {"day": WEEKDAYS[day], "share": round(day_n / len(local), 2)}
        result["typical_hour"] = {"hour": hour, "share": round(hour_n / len(local), 2)}
        result["next_restock_estimate"] = _iso(restocks[-1] + timedelta(days=result["avg_days_between_restocks"]))
        result["confidence"] = "medium" if len(restocks) >= 6 else "low"
    elif restocks:
        result["confidence"] = "too_little_data"
    return result


def restock_overview(db: Session) -> list[dict]:
    products = {p.id: p for p in db.scalars(select(Product))}
    shops = {s.id: s for s in db.scalars(select(Shop))}
    # Only the four columns that are needed, one product page at a time: with months of checks this is
    # a lot of rows for a small server.
    rows = db.execute(
        select(StockSnapshot.product_id, StockSnapshot.shop_id, StockSnapshot.observed_at, StockSnapshot.stock_status,
               StockSnapshot.is_demo)
        .where(StockSnapshot.observed_at >= datetime.now(timezone.utc) - timedelta(days=RESTOCK_WINDOW_DAYS))
        .order_by(StockSnapshot.product_id, StockSnapshot.shop_id, StockSnapshot.observed_at)
        .execution_options(yield_per=2000))
    out = []
    for (pid, sid), group in groupby(rows, key=lambda r: (r.product_id, r.shop_id)):
        product, shop, snaps = products[pid], shops[sid], list(group)
        out.append({"product_id": pid, "product": product.name, "language": product.language, "shop_id": sid,
                    "shop": shop.name, **restock_pair(snaps)})
    return sorted(out, key=lambda r: (-r["restock_count"], r["product"], r["shop"]))


# ---------- market saturation ----------
def _units_on_hand(db: Session, product_id: int | None = None) -> dict[int, int]:
    """Units bought minus units sold, per product."""
    bought = select(PurchaseHistory.product_id, func.sum(PurchaseHistory.quantity)).group_by(PurchaseHistory.product_id)
    sold = (select(PurchaseHistory.product_id, func.sum(SaleRecord.quantity))
            .join(SaleRecord, SaleRecord.lot_id == PurchaseHistory.id).group_by(PurchaseHistory.product_id))
    if product_id is not None:
        bought, sold = (q.where(PurchaseHistory.product_id == product_id) for q in (bought, sold))
    minus = {pid: n for pid, n in db.execute(sold)}
    return {pid: int(n) - int(minus.get(pid, 0)) for pid, n in db.execute(bought)}


def saturation(db: Session, product: Product, now: datetime | None = None, data: MarketData | None = None,
               units: dict[int, int] | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    reasons: list[str] = []
    if data is not None:
        stats, seen = data.stats.get(product.id, []), data.sales.get(product.id, [])
    else:
        stats = db.scalars(select(MarketListingStats).where(
            MarketListingStats.product_id == product.id, MarketListingStats.match_confidence == MatchConfidence.verified,
            MarketListingStats.observed_at >= now - timedelta(days=60)).order_by(MarketListingStats.observed_at)).all()
        seen = db.scalars(select(MarketSale).where(
            MarketSale.product_id == product.id, MarketSale.match_confidence == MatchConfidence.verified,
            MarketSale.observed_at >= now - timedelta(days=28))).all()
    sales = [s for s in seen if s.kind == MarketPriceKind.completed_sale and _aware(s.observed_at) >= now - timedelta(days=28)]
    asks = [s for s in seen if s.kind == MarketPriceKind.asking and _aware(s.observed_at) >= now - timedelta(days=14)]

    recent = [s for s in sales if _aware(s.observed_at) >= now - timedelta(days=14)]
    earlier = [s for s in sales if _aware(s.observed_at) < now - timedelta(days=14)]
    sales_per_week = len(recent) / 2
    listings_now = stats[-1].listing_count if stats else None
    month_ago = [s for s in stats if _aware(s.observed_at) <= now - timedelta(days=21)]
    base = month_ago[-1] if month_ago else (stats[0] if len(stats) >= 2 else None)
    listing_trend = None
    if base is not None and base is not stats[-1] and base.listing_count:
        listing_trend = round((stats[-1].listing_count - base.listing_count) / base.listing_count * 100, 1)
    sales_trend = round((len(recent) - len(earlier)) / len(earlier) * 100, 1) if earlier else None
    weeks_supply = round(listings_now / sales_per_week, 1) if listings_now is not None and sales_per_week else None
    ask_gap = None
    if recent and asks:
        sale_med, ask_med = median(s.price_cents for s in recent), median(a.price_cents for a in asks)
        ask_gap = round((ask_med - sale_med) / sale_med * 100, 1) if sale_med else None
    own = (units if units is not None else _units_on_hand(db, product.id)).get(product.id, 0)

    points = 0
    if weeks_supply is not None:
        if weeks_supply > 8:
            points += 2; reasons.append(f"{listings_now} advertenties tegen {nl(sales_per_week)} verkopen per week: genoeg voor ongeveer {nl(weeks_supply)} weken")
        elif weeks_supply > 4:
            points += 1; reasons.append(f"Genoeg aanbod voor ongeveer {nl(weeks_supply)} weken")
        else:
            reasons.append(f"Aanbod voor maar ongeveer {nl(weeks_supply)} weken: het verkoopt snel")
    elif listings_now is not None and not recent:
        points += 1; reasons.append(f"{listings_now} advertenties, maar geen verkopen in 14 dagen")
    if listing_trend is not None:
        if listing_trend >= 30:
            points += 2; reasons.append(f"{nl(listing_trend)}% meer advertenties in deze periode")
        elif listing_trend >= 15:
            points += 1; reasons.append(f"{nl(listing_trend)}% meer advertenties")
        elif listing_trend <= -15:
            reasons.append(f"{nl(abs(listing_trend))}% minder advertenties: het aanbod krimpt")
    if sales_trend is not None and sales_trend <= -30:
        points += 1; reasons.append(f"{nl(abs(sales_trend))}% minder verkopen dan de twee weken ervoor")
    if ask_gap is not None and ask_gap >= 25:
        points += 1; reasons.append(f"Vraagprijzen liggen {nl(ask_gap)}% boven echte verkopen: verkopers krijgen hun prijs niet")

    has_data = listings_now is not None or bool(sales)
    level = "unknown" if not has_data else "high" if points >= 3 else "medium" if points >= 1 else "low"
    if not has_data:
        reasons.append("Nog geen advertenties of verkopen bekend")
    return {"product_id": product.id, "product": product.name, "language": product.language, "level": level,
            "points": points, "reasons": reasons, "listings_now": listings_now, "listing_trend_pct": listing_trend,
            "sales_last_14d": len(recent), "sales_prev_14d": len(earlier), "sales_trend_pct": sales_trend,
            "sales_per_week": sales_per_week if sales else None, "weeks_of_supply": weeks_supply,
            "ask_vs_sale_gap_pct": ask_gap, "own_units": own,
            "last_listing_check_at": _iso(stats[-1].observed_at) if stats else None,
            "is_demo": product.is_demo or any(s.is_demo for s in stats) or any(s.is_demo for s in sales)}


def saturation_overview(db: Session) -> list[dict]:
    order = {"high": 0, "medium": 1, "low": 2, "unknown": 3}
    data, units = MarketData(db, 60), _units_on_hand(db)
    rows = [saturation(db, p, data=data, units=units) for p in db.scalars(select(Product)).all()]
    return sorted(rows, key=lambda r: (order[r["level"]], r["product"]))
