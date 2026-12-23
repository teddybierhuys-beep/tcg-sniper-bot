"""Opportunity score (0-100), fully explained.

Every component has a maximum, a score and a plain-language reason. Market value comes
only from verified *completed sales*; asking prices never make a product look valuable.
Without enough sales data the status is capped, so a product can't be "Excellent" by guesswork.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.tenancy import without_demo
from app.core.nl import euro, nl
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
                "basis": f"laagste prijs op voorraad, bij {shop.name if shop else 'een winkel'}"}
    if product.target_price_cents is not None:
        return {"price_cents": product.target_price_cents, "shop": None, "shop_id": None, "observed_at": None,
                "actual": False, "is_demo": False, "basis": "nergens op voorraad, dus gerekend met je doelprijs"}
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
        return {"basis": f"{sales['count']} {'verkoop' if sales['count'] == 1 else 'verkopen'} in de laatste {market['window_days']} dagen",
                "from_market": True,
                "conservative": sales["p25_cents"], "normal": sales["median_cents"], "optimistic": sales["p75_cents"]}
    if product.expected_resale_cents:
        e = product.expected_resale_cents
        return {"basis": "je eigen schatting (15% lager en 10% hoger), want er zijn geen verkopen bekend",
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
              "status": "insufficient_data", "status_label": "Te weinig gegevens", "notes": []}
    if purchase is None or scen is None:
        result["notes"].append("Vul bij het product een doelprijs en een verwachte verkoopprijs in, "
                               "of voeg verkopen toe bij Marktprijzen.")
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
        add("price_vs_market", "Prijs tegenover markt", 20, (1 - ratio) / 0.5,
            f"Je koopt voor {ratio * 100:.0f}% van de normale verkoopprijs (alle punten bij 50% of minder)")
    else:
        add("price_vs_market", "Prijs tegenover markt", 20, 0, "Geen verkopen bekend, dus niet te vergelijken", False)
    add("net_profit", "Verwachte nettowinst", 15, normal["net_profit_cents"] / (3 * min_profit) if min_profit else 0,
        f"{euro(normal['net_profit_cents'])} per stuk; alle punten bij 3 keer je minimum van {euro(min_profit)}")
    m = normal["margin_pct"] or 0
    add("margin", "Winstmarge", 10, m / (2 * min_margin) if min_margin else 0, f"{nl(m)}% (alle punten bij {2 * min_margin:.0f}%)")
    r = normal["roi_pct"] or 0
    add("roi", "Rendement op inkoop", 10, r / (2 * min_roi) if min_roi else 0, f"{nl(r)}% (alle punten bij {2 * min_roi:.0f}%)")
    n = sales["count"] if sales else 0
    add("liquidity", "Hoe snel verkoopt het?", 15, n / 20, f"{n} {'verkoop' if n == 1 else 'verkopen'} in 30 dagen (alle punten bij 20)", bool(sales))
    if sales and sales["volatility_pct"] is not None:
        v = sales["volatility_pct"]
        add("volatility", "Stabiele prijs", 10, (30 - v) / 25, f"Verkoopprijzen schommelen {nl(v)}% (alle punten tot 5%, geen vanaf 30%)")
    else:
        add("volatility", "Stabiele prijs", 10, 0, "Minstens 2 verkopen nodig", False)
    add("availability", "Nu te koop", 5, 1 if purchase["actual"] else 0,
        purchase["basis"])
    trend = _listing_trend(db, product.id, data=data)
    if trend is None:
        add("saturation", "Hoeveel aanbod is er?", 5, 0, "Aantal advertenties nog onbekend", False)
    else:
        add("saturation", "Hoeveel aanbod is er?", 5, (0.5 - trend) / 0.5,
            f"Aantal advertenties veranderde {trend * 100:+.0f}% (minder is beter)")
    recent = market["last_observation_at"]
    fresh = recent and datetime.fromisoformat(recent) > datetime.now(timezone.utc) - timedelta(days=14)
    add("data_quality", "Hoe betrouwbaar zijn de cijfers?", 10, (min(n, 10) / 10) * (1 if fresh else 0.5),
        f"{n} {'verkoop' if n == 1 else 'verkopen'}, laatste gegevens {'van de afgelopen' if fresh else 'ouder dan'} 14 dagen")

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
        result["notes"].append("Hoogstens neutraal: er zijn geen verkopen bekend, dus de verkoopprijs is alleen jouw schatting.")
    if not meets and normal["net_profit_cents"] > 0:
        result["notes"].append("Haalt niet al je minimumeisen voor winst, marge en rendement.")
    if not purchase["actual"]:
        result["notes"].append("Nu niet op voorraad. Zo ziet het eruit als je voor je doelprijs kunt kopen.")
    result["status"] = status
    result["status_label"] = {"excellent": "Uitstekende kans", "interesting": "Interessant", "neutral": "Neutraal",
                              "risky": "Riskant", "not_profitable": "Geen winst"}[status]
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
    stmt = select(Product).where(without_demo(db, Product))
    if monitored_only:
        stmt = stmt.where(Product.is_monitored)
    results = [evaluate(db, p, settings, snaps[p.id], data) for p in db.scalars(stmt).all()]
    return sorted(results, key=lambda r: r["score"], reverse=True)
