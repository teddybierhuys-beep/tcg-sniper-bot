"""Multi-Shop Acquisition and Bulk planning.

Given a product and a quantity, spread the purchase over shops that currently have it in stock,
respecting each shop's purchase limit, your own maximum quantity, your budget and shipping costs.
Shops whose terms forbid resale are excluded. The plan is advice: confirming it creates normal
purchase preparations, which still go through every check and your own manual purchase.
"""
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AcquisitionPlan, AcquisitionPlanLine, ConnectionStatus, PlanStatus, Product, Shop, StockStatus, SupplierQuote,
    UserSettings,
)
from app.services.overview import latest_snapshots
from app.services.purchasing import (
    STOCK_FRESH_MINUTES, WorkflowError, budget_status, create_preparation, euro, expected_profit, product_quantity_room,
    restriction_flags, shipping_for, shop_limit,
)

STRATEGIES = ("cheapest", "fewest_shops")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def candidates(db: Session, product: Product) -> tuple[list[dict], list[dict]]:
    """Shops that have the product in stock (latest observation), plus the shops left out and why."""
    now = datetime.now(timezone.utc)
    usable, excluded = [], []
    for snap in latest_snapshots(db):
        if snap.product_id != product.id:
            continue
        shop = db.get(Shop, snap.shop_id)
        if snap.stock_status != StockStatus.in_stock or snap.price_cents is None:
            excluded.append({"shop_id": shop.id, "shop": shop.name,
                             "reason": f"Not in stock ({snap.stock_status.value.replace('_', ' ')})"})
            continue
        flags = restriction_flags(shop)
        if "no_resale" in flags:
            excluded.append({"shop_id": shop.id, "shop": shop.name, "reason": "Shop terms forbid buying for resale"})
            continue
        limit, reason = shop_limit(db, product, shop)
        cap = limit
        if snap.quantity is not None:
            cap = snap.quantity if cap is None else min(cap, snap.quantity)
            if limit is None or snap.quantity < limit:
                reason = f"{snap.quantity} shown in stock"
        age = (now - _aware(snap.observed_at)).total_seconds() / 60
        usable.append({"shop": shop, "price": snap.price_cents, "cap": cap, "reason": reason,
                       "stale": age > STOCK_FRESH_MINUTES, "age_min": round(age), "is_demo": snap.is_demo or shop.is_demo,
                       "business_only": "business_only" in flags,
                       "manual_only": shop.connection_status == ConnectionStatus.unsupported})
    return usable, excluded


def build(db: Session, settings: UserSettings, product: Product, desired: int, strategy: str = "cheapest") -> dict:
    """Compute a plan without saving it."""
    if strategy not in STRATEGIES:
        raise WorkflowError(f"Unknown strategy '{strategy}'")
    usable, excluded = candidates(db, product)
    warnings: list[str] = []

    target = desired
    room = product_quantity_room(db, product)
    if room is not None and room < target:
        warnings.append(f"Your maximum quantity leaves room for {room} more (you asked for {desired}).")
        target = room
    budget = budget_status(db, settings)
    budget_left = budget["remaining_cents"]
    max_purchase = budget["max_purchase_cents"]

    if strategy == "cheapest":
        order = sorted(usable, key=lambda c: (c["price"], c["shop"].name))
    else:  # fewest shops: biggest allowance first, then price
        order = sorted(usable, key=lambda c: (-(c["cap"] if c["cap"] is not None else 10**9), c["price"], c["shop"].name))

    lines, remaining, spend = [], target, 0
    for c in order:
        if remaining <= 0:
            break
        qty = remaining if c["cap"] is None else min(remaining, c["cap"])
        # Respect total budget and per-purchase limit (shipping included).
        while qty > 0:
            sub = qty * c["price"]
            cost = sub + shipping_for(c["shop"], sub)
            over_budget = budget_left is not None and spend + cost > budget_left
            over_single = max_purchase is not None and cost > max_purchase
            if not over_budget and not over_single:
                break
            qty -= 1
        if qty <= 0:
            continue
        sub = qty * c["price"]
        ship = shipping_for(c["shop"], sub)
        spend += sub + ship
        remaining -= qty
        notes = []
        if c["stale"]:
            notes.append(f"stock checked {c['age_min']} min ago: check again")
        if c["business_only"]:
            notes.append("business customers only")
        if c["manual_only"]:
            notes.append("manual-link shop")
        if c["cap"] is None:
            notes.append("no purchase limit recorded")
        lines.append({"shop_id": c["shop"].id, "shop": c["shop"].name, "quantity": qty, "unit_price_cents": c["price"],
                      "shipping_cents": ship, "line_total_cents": sub + ship, "limit_quantity": c["cap"],
                      "limit_reason": c["reason"], "is_demo": c["is_demo"], "notes": notes})

    units = sum(line["quantity"] for line in lines)
    if remaining > 0 and target > 0:
        if budget_left is not None or max_purchase is not None:
            warnings.append(f"Could only plan {units} of {target}: limited by shop limits, stock and/or your budget.")
        else:
            warnings.append(f"Could only plan {units} of {target}: not enough shops with stock within their limits.")
    if not usable:
        warnings.append("No shop currently shows this product in stock.")
    if any(line["notes"] and "no purchase limit recorded" in line["notes"] for line in lines):
        warnings.append("Some shops have no recorded purchase limit: check the product page before buying.")

    shipping_total = sum(line["shipping_cents"] for line in lines)
    profit = None
    if units:
        avg = round((spend - shipping_total) / units)
        profit = expected_profit(db, product, settings, avg, units, shipping_total)
    summary = {
        "requested": desired, "planned_units": units, "shortfall": max(desired - units, 0), "shops_used": len(lines),
        "subtotal_cents": spend - shipping_total, "shipping_cents": shipping_total, "total_cents": spend,
        "avg_unit_cost_cents": round(spend / units) if units else None,
        "expected_profit_cents": profit["net_profit_cents"] if profit else None,
        "expected_roi_pct": profit["roi_pct"] if profit else None,
        "profit_basis": profit["basis"] if profit else "No resale price known",
        "budget_remaining_cents": budget_left, "excluded": excluded, "warnings": warnings,
        "includes_demo": any(line["is_demo"] for line in lines),
    }
    return {"product_id": product.id, "product": product.name, "strategy": strategy, "lines": lines, "summary": summary}


def save(db: Session, settings: UserSettings, product: Product, desired: int, strategy: str, notes: str | None) -> AcquisitionPlan:
    result = build(db, settings, product, desired, strategy)
    plan = AcquisitionPlan(product_id=product.id, desired_quantity=desired, strategy=strategy, summary=result["summary"],
                           notes=notes, status=PlanStatus.draft)
    for line in result["lines"]:
        plan.lines.append(AcquisitionPlanLine(shop_id=line["shop_id"], planned_quantity=line["quantity"],
                                              unit_price_cents=line["unit_price_cents"], shipping_cents=line["shipping_cents"],
                                              limit_quantity=line["limit_quantity"], limit_reason=line["limit_reason"]))
    db.add(plan)
    db.flush()
    return plan


def confirm_plan(db: Session, settings: UserSettings, plan: AcquisitionPlan) -> list:
    """Turn every line into a purchase preparation (which runs all checks). Nothing is bought."""
    if plan.status != PlanStatus.draft:
        raise WorkflowError("Only a draft plan can be confirmed.")
    if not plan.lines:
        raise WorkflowError("This plan has no shops to buy from.")
    product = db.get(Product, plan.product_id)
    created = []
    for line in plan.lines:
        prep = create_preparation(db, settings, product, db.get(Shop, line.shop_id), line.planned_quantity, plan_id=plan.id,
                                  note=f"From acquisition plan #{plan.id}")
        line.confirmed_quantity = line.planned_quantity
        created.append(prep)
    plan.status = PlanStatus.confirmed
    return created


def compare_sources(db: Session, settings: UserSettings, product: Product, quantity: int) -> dict:
    """Bulk view: buying N units at retail shops versus supplier (wholesale) quotes."""
    retail = build(db, settings, product, quantity, "cheapest")
    today = date.today()
    room = product_quantity_room(db, product)
    quotes = []
    for q in db.scalars(select(SupplierQuote).where(SupplierQuote.product_id == product.id)).all():
        problems = []
        if q.valid_until and q.valid_until < today:
            problems.append("quote expired")
        if q.minimum_quantity and quantity < q.minimum_quantity:
            problems.append(f"minimum order {q.minimum_quantity}")
        if q.resale_permitted is False:
            problems.append("supplier does not permit resale")
        elif q.resale_permitted is None:
            problems.append("resale permission unknown")
        if not q.supplier.verified:
            problems.append("supplier not verified")
        units = max(quantity, q.minimum_quantity or 0)
        if room is not None and units > room:
            problems.append(f"more than your maximum quantity allows (room for {room})")
        total = q.unit_price_cents * units + (q.shipping_cents or 0)
        prof = expected_profit(db, product, settings, q.unit_price_cents, units, q.shipping_cents or 0)
        quotes.append({"quote_id": q.id, "supplier_id": q.supplier_id, "supplier": q.supplier.name,
                       "supplier_status": q.supplier.status.value, "verified": q.supplier.verified,
                       "description": q.description, "units": units, "unit_price_cents": q.unit_price_cents,
                       "shipping_cents": q.shipping_cents, "total_cents": total, "avg_unit_cost_cents": round(total / units),
                       "expected_profit_cents": prof["net_profit_cents"] if prof else None,
                       "valid_until": q.valid_until.isoformat() if q.valid_until else None,
                       "usable": not any(p in ("quote expired", "supplier does not permit resale") for p in problems),
                       "problems": problems})
    quotes.sort(key=lambda q: q["avg_unit_cost_cents"])
    options = [("Retail shops", retail["summary"]["avg_unit_cost_cents"])] + [
        (q["supplier"], q["avg_unit_cost_cents"]) for q in quotes if q["usable"]]
    options = [o for o in options if o[1] is not None]
    best = min(options, key=lambda o: o[1]) if options else None
    return {"product_id": product.id, "product": product.name, "quantity": quantity, "retail": retail, "quotes": quotes,
            "cheapest": {"source": best[0], "avg_unit_cost_cents": best[1],
                         "text": f"{best[0]} at {euro(best[1])} per unit"} if best else None}
