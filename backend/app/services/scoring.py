"""Opportunity score (0-100), fully explained.

Every component has a maximum, a score and a plain-language reason. Market value comes
only from verified *completed sales*; asking prices never make a product look valuable.
Without enough sales data the status is capped, so a product can't be "Excellent" by guesswork.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    MarketListingStats, MarketPriceKind, MarketSale, MatchConfidence, Product, Shop, StockStatus, UserSettings,
)
from app.services.market import MarketData, market_overview
from app.services.overview import latest_snapshots
from app.services.profit import ProfitInput, calculate


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def best_purchase(db: Session, product: Product, snapshots=None) -> dict | None:
    snaps = [s for s in (snapshots if snapshots is not None else latest_snapshots(db))
             if s.product_id == product.id and s.stock_status == StockStatus.in_stock and s.price_cents is not None]
    # A shop whose terms forbid resale is never a purchase source for a reselling opportunity.
    snaps = [s for s in snaps if not any(r.kind == "no_resale" for r in db.get(Shop, s.shop_id).restrictions)]
    if snaps:
        best = min(snaps, key=lambda s: s.price_cents)
        shop = db.get(Shop, best.shop_id)
        return {"price_cents": best.price_cents, "shop": shop.name if shop else None, "shop_id": best.shop_id,
                "observed_at": _iso(best.observed_at), "actual": True, "is_demo": best.is_demo,
                "basis": f"Lowest in-stock price at {shop.name if shop else 'a shop'}"}
    if product.target_price_cents is not None:
        return {"price_cents": product.target_price_cents, "shop": None, "shop_id": None, "observed_at": None,
                "actual": False, "is_demo": False, "basis": "Not in stock anywhere: using your target price (hypothetical)"}
    return None


def profit_input(settings: UserSettings, purchase: int, resale: int, quantity: int = 1) -> ProfitInput:
    return ProfitInput(
        purchase_price_cents=purchase, resale_price_cents=resale, quantity=quantity,
        marketplace_fee_pct=float(settings.marketplace_fee_pct), payment_fee_pct=float(settings.payment_fee_pct),
        payment_fee_fixed_cents=settings.payment_fee_fixed_cents, outbound_shipping_cents=settings.outbound_shipping_cents,
        packaging_cents=settings.packaging_cents, tax_pct=float(settings.tax_pct))


def resale_scenarios(product: Product, market: dict) -> dict | None:
    sales = market["completed_sales"]
    if sales:
        return {"basis": f"Completed sales: {sales['count']} in the last {market['window_days']} days",
                "from_market": True,
                "conservative": sales["p25_cents"], "normal": sales["median_cents"], "optimistic": sales["p75_cents"]}
    if product.expected_resale_cents:
        e = product.expected_resale_cents
        return {"basis": "No completed sales recorded: based on your own expected resale price (−15% / +10%)",
                "from_market": False, "conservative": round(e * 0.85), "normal": e, "optimistic": round(e * 1.10)}
    return None


def evaluate(db: Session, product: Product, settings: UserSettings, snapshots=None,
             data: MarketData | None = None) -> dict:
    market = market_overview(db, product.id, 30, data=data)
    purchase = best_purchase(db, product, snapshots)
    scen = resale_scenarios(product, market)
    result = {"product_id": product.id, "product": product.name, "language": product.language,
              "is_demo": product.is_demo or bool(purchase and purchase["is_demo"]) or market["includes_demo"],
              "purchase": purchase, "market": market, "scenarios": None, "components": [], "score": 0,
              "status": "insufficient_data", "status_label": "Not enough data", "notes": []}
    if purchase is None or scen is None:
        result["notes"].append("Needs a purchase price (in-stock shop price or your target price) and a resale price "
                               "(completed sales or your expected resale price).")
        return result

    scenarios = {k: calculate(profit_input(settings, purchase["price_cents"], scen[k])) for k in ("conservative", "normal", "optimistic")}
    result["scenarios"] = {"basis": scen["basis"], "from_market": scen["from_market"], **scenarios}
    normal = scenarios["normal"]
    sales = market["completed_sales"]
    min_profit, min_margin, min_roi = settings.min_profit_cents, float(settings.min_margin_pct), float(settings.min_roi_pct)
    comps = []

    def add(key, label, maxpts, frac, reason, has_data=True):
        comps.append({"key": key, "label": label, "max": maxpts, "score": round(maxpts * _clamp(frac), 1),
                      "reason": reason, "has_data": has_data})

    if sales:
        ratio = purchase["price_cents"] / sales["median_cents"]
        add("price_vs_market", "Price vs market", 20, (1 - ratio) / 0.5,
            f"Buy at {ratio * 100:.0f}% of the median sale price (full points at 50% or less)")
    else:
        add("price_vs_market", "Price vs market", 20, 0, "No completed sales recorded, so no market comparison", False)
    add("net_profit", "Expected net profit", 15, normal["net_profit_cents"] / (3 * min_profit) if min_profit else 0,
        f"€{normal['net_profit_cents'] / 100:.2f} per unit (normal scenario); full points at 3× your minimum of €{min_profit / 100:.2f}")
    m = normal["margin_pct"] or 0
    add("margin", "Profit margin", 10, m / (2 * min_margin) if min_margin else 0, f"{m:.1f}% (full points at {2 * min_margin:.0f}%)")
    r = normal["roi_pct"] or 0
    add("roi", "Return on investment", 10, r / (2 * min_roi) if min_roi else 0, f"{r:.1f}% (full points at {2 * min_roi:.0f}%)")
    n = sales["count"] if sales else 0
    add("liquidity", "Market liquidity", 15, n / 20, f"{n} completed sales in 30 days (full points at 20)", bool(sales))
    if sales and sales["volatility_pct"] is not None:
        v = sales["volatility_pct"]
        add("volatility", "Price stability", 10, (30 - v) / 25, f"Sale prices vary {v:.1f}% (full points at ≤5%, none at ≥30%)")
    else:
        add("volatility", "Price stability", 10, 0, "Needs at least 2 completed sales", False)
    add("availability", "Can buy now", 5, 1 if purchase["actual"] else 0,
        purchase["basis"])
    trend = _listing_trend(db, product.id, data=data)
    if trend is None:
        add("saturation", "Market saturation", 5, 0, "No listing-count history yet", False)
    else:
        add("saturation", "Market saturation", 5, (0.5 - trend) / 0.5,
            f"Number of listings changed {trend * 100:+.0f}% over the period (fewer listings is better)")
    recent = market["last_observation_at"]
    fresh = recent and datetime.fromisoformat(recent) > datetime.now(timezone.utc) - timedelta(days=14)
    add("data_quality", "Data quality", 10, (min(n, 10) / 10) * (1 if fresh else 0.5),
        f"{n} verified sales, latest data {'within' if fresh else 'older than'} 14 days")

    score = round(sum(c["score"] for c in comps))
    result["components"], result["score"] = comps, score
    meets = (normal["net_profit_cents"] >= min_profit and m >= min_margin and r >= min_roi)
    if normal["net_profit_cents"] <= 0:
        status = "not_profitable"
    elif score >= 75 and meets:
        status = "excellent"
    elif score >= 55 and meets:
        status = "interesting"
    elif score >= 40:
        status = "neutral"
    else:
        status = "risky"
    if not sales and status in ("excellent", "interesting"):
        status = "neutral"
        result["notes"].append("Capped at Neutral: no completed sales data, so the resale price is only your estimate.")
    if not meets and normal["net_profit_cents"] > 0:
        result["notes"].append("Does not meet all your minimum profit / margin / ROI requirements.")
    if not purchase["actual"]:
        result["notes"].append("Not currently in stock: this is what it would look like at your target price.")
    result["status"] = status
    result["status_label"] = {"excellent": "Excellent opportunity", "interesting": "Interesting", "neutral": "Neutral",
                              "risky": "Risky", "not_profitable": "Not profitable"}[status]
    return result


def _listing_trend(db: Session, product_id: int, days: int = 30, data: MarketData | None = None) -> float | None:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = data.stats.get(product_id, ()) if data is not None else db.scalars(select(MarketListingStats).where(
        MarketListingStats.product_id == product_id, MarketListingStats.observed_at >= since,
        MarketListingStats.match_confidence == MatchConfidence.verified).order_by(MarketListingStats.observed_at)).all()
    if len(rows) < 2 or rows[0].listing_count == 0:
        return None
    return (rows[-1].listing_count - rows[0].listing_count) / rows[0].listing_count


def evaluate_all(db: Session, settings: UserSettings, monitored_only: bool = False) -> list[dict]:
    snaps = defaultdict(list)
    for s in latest_snapshots(db):
        snaps[s.product_id].append(s)
    data = MarketData(db, 30)
    stmt = select(Product)
    if monitored_only:
        stmt = stmt.where(Product.is_monitored)
    results = [evaluate(db, p, settings, snaps[p.id], data) for p in db.scalars(stmt).all()]
    return sorted(results, key=lambda r: r["score"], reverse=True)
