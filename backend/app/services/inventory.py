"""Inventory, sales and deal history.

Inventory is built from registered purchases ("lots"): what you bought, minus what you sold.
Realized profit comes from sales you recorded. Unrealized profit is an estimate: it uses the
median of verified completed sales (last 30 days) when available, otherwise your own expected
resale price (labelled as an estimate), otherwise it is left empty. Asking prices are never used.
"""
from collections import defaultdict
from datetime import timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    DealDecision, DealRecord, Product, PurchaseHistory, SaleRecord, Shop, UserSettings,
)
from app.services.market import market_overview
from app.services.profit import calculate
from app.services.scoring import evaluate, profit_input


class InventoryError(Exception):
    pass


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def sold_quantity(db: Session, lot_id: int, exclude_sale_id: int | None = None) -> int:
    stmt = select(func.coalesce(func.sum(SaleRecord.quantity), 0)).where(SaleRecord.lot_id == lot_id)
    if exclude_sale_id is not None:
        stmt = stmt.where(SaleRecord.id != exclude_sale_id)
    return db.scalar(stmt) or 0


def unit_cost(lot: PurchaseHistory) -> float:
    """Cost per unit including the inbound shipping of that order."""
    return lot.total_cents / lot.quantity if lot.quantity else 0


def sale_profit(sale: SaleRecord, lot: PurchaseHistory) -> dict:
    revenue = sale.sale_price_cents * sale.quantity
    costs = sale.fees_cents + sale.shipping_cost_cents + sale.other_costs_cents
    cost_basis = round(unit_cost(lot) * sale.quantity)
    return {"revenue_cents": revenue, "selling_costs_cents": costs, "cost_basis_cents": cost_basis,
            "profit_cents": revenue - costs - cost_basis}


def current_value(db: Session, product: Product) -> dict:
    market = market_overview(db, product.id, 30)
    sales = market["completed_sales"]
    if sales:
        return {"unit_value_cents": sales["median_cents"], "basis": "market",
                "basis_text": f"middelste prijs van {sales['count']} {'verkoop' if sales['count'] == 1 else 'verkopen'} in 30 dagen", "includes_demo": market["includes_demo"]}
    if product.expected_resale_cents:
        return {"unit_value_cents": product.expected_resale_cents, "basis": "estimate",
                "basis_text": "je eigen schatting (geen recente verkopen bekend)", "includes_demo": False}
    return {"unit_value_cents": None, "basis": "unknown", "basis_text": "onbekend, vul bij het product een verwachte verkoopprijs in",
            "includes_demo": False}


def lot_out(db: Session, lot: PurchaseHistory, settings: UserSettings, value_cache: dict | None = None,
            sales: list[SaleRecord] | None = None) -> dict:
    product = db.get(Product, lot.product_id)
    shop = db.get(Shop, lot.shop_id) if lot.shop_id else None
    if sales is None:
        sales = db.scalars(select(SaleRecord).where(SaleRecord.lot_id == lot.id).order_by(SaleRecord.sold_at)).all()
    sold = sum(s.quantity for s in sales)
    remaining = lot.quantity - sold
    cost = unit_cost(lot)
    cache = value_cache if value_cache is not None else {}
    if product.id not in cache:
        cache[product.id] = current_value(db, product)
    value = cache[product.id]
    market_value = unrealized = None
    if remaining > 0 and value["unit_value_cents"] is not None:
        market_value = value["unit_value_cents"] * remaining
        unrealized = calculate(profit_input(settings, round(cost), value["unit_value_cents"], remaining))["net_profit_cents"]
    realized = [sale_profit(s, lot) for s in sales]
    return {
        "id": lot.id, "product_id": product.id, "product": product.name, "language": product.language,
        "shop_id": lot.shop_id, "shop": shop.name if shop else None, "source": "app" if lot.preparation_id else "manual",
        "preparation_id": lot.preparation_id, "quantity": lot.quantity, "sold": sold, "remaining": remaining,
        "unit_price_cents": lot.unit_price_cents, "shipping_cents": lot.shipping_cents, "total_cents": lot.total_cents,
        "unit_cost_cents": round(cost), "cost_on_hand_cents": round(cost * remaining),
        "unit_value_cents": value["unit_value_cents"], "value_basis": value["basis"], "value_basis_text": value["basis_text"],
        "market_value_cents": market_value, "unrealized_profit_cents": unrealized,
        "realized_profit_cents": sum(r["profit_cents"] for r in realized),
        "revenue_cents": sum(r["revenue_cents"] for r in realized),
        "ordered_at": _iso(lot.ordered_at), "order_reference": lot.order_reference, "location": lot.location,
        "notes": lot.notes, "is_demo": lot.is_demo or value["includes_demo"],
        "sales": [{"id": s.id, "quantity": s.quantity, "sale_price_cents": s.sale_price_cents, "platform": s.platform,
                   "fees_cents": s.fees_cents, "shipping_cost_cents": s.shipping_cost_cents,
                   "other_costs_cents": s.other_costs_cents, "sold_at": _iso(s.sold_at), "reference": s.reference,
                   "notes": s.notes, "is_demo": s.is_demo, **r} for s, r in zip(sales, realized)],
    }


def inventory(db: Session, settings: UserSettings) -> dict:
    cache: dict = {}
    rows = db.scalars(select(PurchaseHistory).order_by(PurchaseHistory.ordered_at.desc())).all()
    # Everything at once instead of three questions per line, so a long list stays fast.
    sales: dict[int, list[SaleRecord]] = defaultdict(list)
    for sale in db.scalars(select(SaleRecord).order_by(SaleRecord.sold_at)):
        sales[sale.lot_id].append(sale)
    # Keeping these in hand lets db.get() in lot_out answer from memory.
    loaded = [db.scalars(select(Product).where(Product.id.in_({r.product_id for r in rows}))).all(),
              db.scalars(select(Shop).where(Shop.id.in_({r.shop_id for r in rows if r.shop_id}))).all()]
    lots = [lot_out(db, lot, settings, cache, sales[lot.id]) for lot in rows]
    del loaded
    on_hand = [x for x in lots if x["remaining"] > 0]
    valued = [x for x in on_hand if x["market_value_cents"] is not None]
    summary = {
        "lots": len(lots), "units_on_hand": sum(x["remaining"] for x in on_hand),
        "units_sold": sum(x["sold"] for x in lots),
        "cost_on_hand_cents": sum(x["cost_on_hand_cents"] for x in on_hand),
        "market_value_cents": sum(x["market_value_cents"] for x in valued) if valued else None,
        "unrealized_profit_cents": sum(x["unrealized_profit_cents"] for x in valued) if valued else None,
        "units_valued_by_market": sum(x["remaining"] for x in valued if x["value_basis"] == "market"),
        "units_valued_by_estimate": sum(x["remaining"] for x in valued if x["value_basis"] == "estimate"),
        "units_without_value": sum(x["remaining"] for x in on_hand if x["market_value_cents"] is None),
        "revenue_cents": sum(x["revenue_cents"] for x in lots),
        "realized_profit_cents": sum(x["realized_profit_cents"] for x in lots),
        "includes_demo": any(x["is_demo"] for x in lots),
    }
    return {"summary": summary, "lots": lots}


def validate_sale_quantity(db: Session, lot: PurchaseHistory, quantity: int, exclude_sale_id: int | None = None) -> None:
    left = lot.quantity - sold_quantity(db, lot.id, exclude_sale_id)
    if quantity > left:
        raise InventoryError(f"Hiervan {'is er' if left == 1 else 'zijn er'} nog maar {left} op voorraad.")


def monthly(db: Session, months: int = 12) -> list[dict]:
    """Spent (registered purchases) and sales revenue / realized profit per calendar month."""
    rows: dict[str, dict] = defaultdict(lambda: {"spent_cents": 0, "revenue_cents": 0, "realized_profit_cents": 0})
    purchases = db.scalars(select(PurchaseHistory)).all()
    for h in purchases:
        rows[h.ordered_at.strftime("%Y-%m")]["spent_cents"] += h.total_cents
    lots = {lot.id: lot for lot in purchases}
    for s in db.scalars(select(SaleRecord)).all():
        r = sale_profit(s, lots[s.lot_id])
        key = s.sold_at.strftime("%Y-%m")
        rows[key]["revenue_cents"] += r["revenue_cents"]
        rows[key]["realized_profit_cents"] += r["profit_cents"]
    return [{"month": k, **v} for k, v in sorted(rows.items())][-months:]


# ---------- deal history ----------
def record_deal(db: Session, settings: UserSettings, product: Product, decision: DealDecision, reason: str | None = None,
                shop_id: int | None = None, preparation_id: int | None = None, buy_price_cents: int | None = None) -> DealRecord:
    ev = evaluate(db, product, settings)
    normal = ev["scenarios"]["normal"] if ev["scenarios"] else None
    sales = ev["market"]["completed_sales"]
    purchase = ev["purchase"]
    deal = DealRecord(
        product_id=product.id, decision=decision, reason=reason, preparation_id=preparation_id,
        shop_id=shop_id if shop_id is not None else (purchase["shop_id"] if purchase else None),
        score=ev["score"] if ev["status"] != "insufficient_data" else None, status=ev["status"],
        buy_price_cents=buy_price_cents if buy_price_cents is not None else (purchase["price_cents"] if purchase else None),
        expected_resale_cents=normal["inputs"]["resale_price_cents"] if normal else None,
        expected_profit_cents=normal["net_profit_per_unit_cents"] if normal else None,
        market_median_cents=sales["median_cents"] if sales else None,
        resale_from_market=bool(ev["scenarios"] and ev["scenarios"]["from_market"]), is_demo=ev["is_demo"])
    db.add(deal)
    db.flush()
    return deal


def deal_out(db: Session, d: DealRecord, settings: UserSettings) -> dict:
    product = db.get(Product, d.product_id)
    shop = db.get(Shop, d.shop_id) if d.shop_id else None
    now_sales = market_overview(db, product.id, 30)["completed_sales"]
    now_median = now_sales["median_cents"] if now_sales else None
    retro: dict = {"market_median_now_cents": now_median,
                   "median_change_pct": round((now_median - d.market_median_cents) / d.market_median_cents * 100, 1)
                   if now_median and d.market_median_cents else None}
    if d.decision == DealDecision.bought and d.preparation_id:
        lots = db.scalars(select(PurchaseHistory).where(PurchaseHistory.preparation_id == d.preparation_id)).all()
        units = sum(lot.quantity for lot in lots)
        sold = realized = 0
        for lot in lots:
            for s in db.scalars(select(SaleRecord).where(SaleRecord.lot_id == lot.id)).all():
                sold += s.quantity
                realized += sale_profit(s, lot)["profit_cents"]
        retro.update({"units_bought": units, "units_sold": sold, "realized_profit_cents": realized if sold else None,
                      "realized_per_unit_cents": round(realized / sold) if sold else None})
        if sold and d.expected_profit_cents is not None:
            retro["vs_expected_per_unit_cents"] = round(realized / sold) - d.expected_profit_cents
    elif d.decision == DealDecision.skipped and now_median and d.buy_price_cents:
        # Hypothetical, based on today's verified sales: what one unit would have made.
        retro["hypothetical_profit_per_unit_cents"] = calculate(
            profit_input(settings, d.buy_price_cents, now_median))["net_profit_cents"]
    return {"id": d.id, "product_id": d.product_id, "product": product.name, "language": product.language,
            "shop_id": d.shop_id, "shop": shop.name if shop else None, "preparation_id": d.preparation_id,
            "decision": d.decision.value, "reason": d.reason, "decided_at": _iso(d.decided_at), "score": d.score,
            "status": d.status, "buy_price_cents": d.buy_price_cents, "expected_resale_cents": d.expected_resale_cents,
            "expected_profit_cents": d.expected_profit_cents, "market_median_cents": d.market_median_cents,
            "resale_from_market": d.resale_from_market, "is_demo": d.is_demo, "retro": retro}


def deals_summary(items: list[dict]) -> dict:
    bought = [d for d in items if d["decision"] == "bought"]
    with_result = [d for d in bought if d["retro"].get("realized_profit_cents") is not None]
    diffs = [d["retro"]["vs_expected_per_unit_cents"] for d in with_result if "vs_expected_per_unit_cents" in d["retro"]]
    return {"total": len(items), "bought": len(bought), "skipped": sum(d["decision"] == "skipped" for d in items),
            "watching": sum(d["decision"] == "watching" for d in items),
            "realized_profit_cents": sum(d["retro"]["realized_profit_cents"] for d in with_result) if with_result else None,
            "avg_vs_expected_per_unit_cents": round(sum(diffs) / len(diffs)) if diffs else None,
            "deals_with_results": len(with_result)}
