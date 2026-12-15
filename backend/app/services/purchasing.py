"""Purchase Manager: the controlled buying workflow.

The app never adds to a cart, never orders and never pays. It prepares a purchase, verifies it
(stock, price, limits, budget, profit, shop rules) and hands the user a link to the shop. The user
buys on the shop's own website and then registers the order here.

Status flow:
    detected -> evaluating (a blocking check failed) | ready_for_review (all checks passed)
    ready_for_review -> cart_prepared (user put it in the shop's cart themselves)
    ready_for_review | cart_prepared -> user_confirmed (checks are run again first)
    user_confirmed -> ordered (user enters what they actually paid) | failed
    any active status -> cancelled
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.base import utcnow
from app.models import (
    ACTIVE_STATUSES, RESERVING_STATUSES, BudgetAllocation, BudgetScope, Product, ProductWatchlist,
    PurchaseHistory, PurchasePreparation, PurchaseStatus, Shop, StockSnapshot, StockStatus, UserSettings,
)
from app.services.market import market_overview
from app.services.profit import calculate
from app.services.scoring import evaluate, profit_input, resale_scenarios

STOCK_FRESH_MINUTES = 60          # a stock observation older than this must be re-checked before buying

# Which transitions the user may make by hand (verification / ordering have their own endpoints).
MANUAL_TRANSITIONS = {
    PurchaseStatus.ready_for_review: {PurchaseStatus.cart_prepared, PurchaseStatus.cancelled},
    PurchaseStatus.cart_prepared: {PurchaseStatus.ready_for_review, PurchaseStatus.cancelled},
    PurchaseStatus.detected: {PurchaseStatus.cancelled},
    PurchaseStatus.evaluating: {PurchaseStatus.cancelled},
    PurchaseStatus.user_confirmed: {PurchaseStatus.failed, PurchaseStatus.cancelled},
}


class WorkflowError(Exception):
    """A request that is not allowed in the current state (shown to the user as-is)."""


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def euro(cents: int | None) -> str:
    return "—" if cents is None else f"€{cents / 100:,.2f}"


# ---------- budget ----------
def _reserved_query(exclude_id: int | None = None):
    stmt = select(PurchasePreparation).where(PurchasePreparation.status.in_(RESERVING_STATUSES))
    if exclude_id is not None:
        stmt = stmt.where(PurchasePreparation.id != exclude_id)
    return stmt


def budget_status(db: Session, settings: UserSettings, exclude_id: int | None = None) -> dict:
    """Total / reserved / spent / remaining. Reserved = purchases you are reviewing or confirmed but not
    yet ordered. Spent = registered orders (purchase history)."""
    reserved = sum(p.total_cents or 0 for p in db.scalars(_reserved_query(exclude_id)).all())
    spent = db.scalar(select(func.coalesce(func.sum(PurchaseHistory.total_cents), 0))) or 0
    total = settings.total_budget_cents
    return {"total_cents": total, "reserved_cents": reserved, "spent_cents": spent,
            "remaining_cents": None if total is None else total - reserved - spent,
            "max_purchase_cents": settings.max_purchase_cents}


def _scope_usage(db: Session, scope: BudgetScope, scope_id: int, exclude_id: int | None = None) -> int:
    def matches(product_id: int, shop_id: int | None) -> bool:
        if scope == BudgetScope.product:
            return product_id == scope_id
        if scope == BudgetScope.shop:
            return shop_id == scope_id
        product = db.get(Product, product_id)
        return bool(product and product.set_id == scope_id)

    used = sum(p.total_cents or 0 for p in db.scalars(_reserved_query(exclude_id)).all() if matches(p.product_id, p.shop_id))
    used += sum(h.total_cents for h in db.scalars(select(PurchaseHistory)).all() if matches(h.product_id, h.shop_id))
    return used


def allocation_usage(db: Session, exclude_id: int | None = None) -> list[dict]:
    out = []
    for a in db.scalars(select(BudgetAllocation).order_by(BudgetAllocation.scope, BudgetAllocation.scope_id)).all():
        used = _scope_usage(db, a.scope, a.scope_id, exclude_id)
        out.append({"id": a.id, "scope": a.scope.value, "scope_id": a.scope_id, "limit_cents": a.limit_cents,
                    "used_cents": used, "remaining_cents": a.limit_cents - used, "notes": a.notes})
    return out


# ---------- quantity limits ----------
def owned_quantity(db: Session, product_id: int) -> int:
    return db.scalar(select(func.coalesce(func.sum(PurchaseHistory.quantity), 0))
                     .where(PurchaseHistory.product_id == product_id)) or 0


def reserved_quantity(db: Session, product_id: int, exclude_id: int | None = None) -> int:
    stmt = select(func.coalesce(func.sum(PurchasePreparation.quantity), 0)).where(
        PurchasePreparation.product_id == product_id, PurchasePreparation.status.in_(RESERVING_STATUSES))
    if exclude_id is not None:
        stmt = stmt.where(PurchasePreparation.id != exclude_id)
    return db.scalar(stmt) or 0


def shop_limit(db: Session, product: Product, shop: Shop) -> tuple[int | None, str | None]:
    """Strictest known per-order / per-customer limit for this product at this shop."""
    limits: list[tuple[int, str]] = []
    wl = db.scalar(select(ProductWatchlist).where(ProductWatchlist.product_id == product.id,
                                                  ProductWatchlist.shop_id == shop.id))
    if wl and wl.max_per_order:
        limits.append((wl.max_per_order, f"{shop.name} sells at most {wl.max_per_order} per order of this product"))
    for r in shop.restrictions:
        if r.kind in ("max_per_order", "max_per_customer") and r.max_quantity:
            label = "per order" if r.kind == "max_per_order" else "per customer"
            limits.append((r.max_quantity, f"{shop.name} limit: {r.max_quantity} {label}"))
    if not limits:
        return None, None
    return min(limits, key=lambda x: x[0])


def product_quantity_room(db: Session, product: Product, exclude_id: int | None = None) -> int | None:
    """How many more units your own maximum allows (None = you set no maximum)."""
    if product.max_quantity is None:
        return None
    return max(product.max_quantity - owned_quantity(db, product.id) - reserved_quantity(db, product.id, exclude_id), 0)


def shipping_for(shop: Shop, subtotal_cents: int) -> int:
    if shop.default_shipping_cents is None:
        return 0
    if shop.free_shipping_from_cents is not None and subtotal_cents >= shop.free_shipping_from_cents:
        return 0
    return shop.default_shipping_cents


def latest_snapshot(db: Session, product_id: int, shop_id: int) -> StockSnapshot | None:
    return db.scalar(select(StockSnapshot).where(StockSnapshot.product_id == product_id, StockSnapshot.shop_id == shop_id)
                     .order_by(StockSnapshot.observed_at.desc()).limit(1))


def restriction_flags(shop: Shop) -> dict[str, list[str]]:
    flags: dict[str, list[str]] = {}
    for r in shop.restrictions:
        if r.kind in ("no_resale", "no_automation", "business_only"):
            flags.setdefault(r.kind, []).append(r.description or r.kind.replace("_", " "))
    return flags


def expected_profit(db: Session, product: Product, settings: UserSettings, unit_price: int, quantity: int,
                    shipping: int) -> dict | None:
    scen = resale_scenarios(product, market_overview(db, product.id, 30))
    if scen is None:
        return None
    inp = profit_input(settings, unit_price, scen["normal"], quantity)
    inp.inbound_shipping_cents = shipping
    result = calculate(inp)
    return {"net_profit_cents": result["net_profit_cents"], "margin_pct": result["margin_pct"], "roi_pct": result["roi_pct"],
            "resale_cents": scen["normal"], "from_market": scen["from_market"], "basis": scen["basis"]}


# ---------- verification ----------
@dataclass
class CheckResult:
    checks: list[dict] = field(default_factory=list)

    def add(self, key: str, label: str, ok: bool, detail: str, blocking: bool = True) -> None:
        self.checks.append({"key": key, "label": label, "ok": ok, "blocking": blocking and not ok, "detail": detail})

    @property
    def passed(self) -> bool:
        return not any(c["blocking"] for c in self.checks)


def verify(db: Session, prep: PurchasePreparation, settings: UserSettings) -> CheckResult:
    """Run every check, update price/shipping/profit on the preparation and return the results."""
    product, shop = db.get(Product, prep.product_id), db.get(Shop, prep.shop_id)
    res = CheckResult()
    now = datetime.now(timezone.utc)

    # 1. Stock: a recent in-stock observation for this exact product at this shop.
    snap = latest_snapshot(db, product.id, shop.id)
    if snap is None:
        res.add("stock", "In stock", False, f"No stock observation for {shop.name} yet. Check the shop and record it.")
    else:
        age_min = (now - _aware(snap.observed_at)).total_seconds() / 60
        fresh = age_min <= STOCK_FRESH_MINUTES
        in_stock = snap.stock_status == StockStatus.in_stock
        detail = (f"{snap.stock_status.value.replace('_', ' ')} at {shop.name}, observed {age_min:.0f} min ago"
                  + (" (demo data)" if snap.is_demo else ""))
        if in_stock and not fresh:
            detail += f": older than {STOCK_FRESH_MINUTES} min, check again"
        res.add("stock", "In stock", in_stock and fresh, detail)
        if snap.quantity is not None and snap.quantity < prep.quantity:
            res.add("stock_quantity", "Enough units", False, f"Shop shows only {snap.quantity} available")
        if snap.product_url and not prep.product_url:
            prep.product_url = snap.product_url
        if snap.is_demo:
            prep.is_demo = True

    # 2. Current price.
    price = snap.price_cents if snap else None
    if price is None:
        res.add("price", "Current price known", False, "No current price recorded for this shop")
    else:
        if prep.unit_price_cents is not None and prep.unit_price_cents != price:
            res.add("price", "Current price known", True,
                    f"Price changed from {euro(prep.unit_price_cents)} to {euro(price)}: totals updated", blocking=False)
        else:
            res.add("price", "Current price known", True, f"{euro(price)} per unit")
        prep.unit_price_cents = price
    if not prep.product_url:
        wl = db.scalar(select(ProductWatchlist).where(ProductWatchlist.product_id == product.id,
                                                      ProductWatchlist.shop_id == shop.id))
        prep.product_url = wl.product_url if wl else None

    unit = prep.unit_price_cents
    subtotal = (unit or 0) * prep.quantity
    prep.shipping_cents = shipping_for(shop, subtotal)
    prep.total_cents = subtotal + prep.shipping_cents if unit is not None else None

    # 3. Your maximum price.
    if product.max_price_cents is None:
        res.add("max_price", "Within your maximum price", True, "You set no maximum price for this product", blocking=False)
    elif unit is not None:
        res.add("max_price", "Within your maximum price", unit <= product.max_price_cents,
                f"{euro(unit)} vs your maximum {euro(product.max_price_cents)}")

    # 4. Quantity: shop limit and your own maximum.
    limit, reason = shop_limit(db, product, shop)
    if limit is not None:
        res.add("shop_limit", "Within the shop's purchase limit", prep.quantity <= limit,
                f"{prep.quantity} requested; {reason}")
    else:
        res.add("shop_limit", "Within the shop's purchase limit", True,
                "No purchase limit recorded for this shop. Check the product page.", blocking=False)
    room = product_quantity_room(db, product, prep.id)
    if room is None:
        res.add("own_max", "Within your maximum quantity", True, "You set no maximum quantity", blocking=False)
    else:
        res.add("own_max", "Within your maximum quantity", prep.quantity <= room,
                f"{prep.quantity} requested; room for {room} more (max {product.max_quantity}, "
                f"bought {owned_quantity(db, product.id)}, reserved {reserved_quantity(db, product.id, prep.id)})")

    # 5. Budget.
    total = prep.total_cents or 0
    b = budget_status(db, settings, exclude_id=prep.id)
    if b["remaining_cents"] is None:
        res.add("budget", "Within budget", True, "No total budget set", blocking=False)
    else:
        res.add("budget", "Within budget", total <= b["remaining_cents"],
                f"{euro(total)} vs {euro(b['remaining_cents'])} remaining")
    if b["max_purchase_cents"] is not None:
        res.add("max_purchase", "Within your per-purchase limit", total <= b["max_purchase_cents"],
                f"{euro(total)} vs limit {euro(b['max_purchase_cents'])}")
    for a in allocation_usage(db, exclude_id=prep.id):
        applies = ((a["scope"] == "product" and a["scope_id"] == product.id) or (a["scope"] == "shop" and a["scope_id"] == shop.id)
                   or (a["scope"] == "set" and a["scope_id"] == product.set_id))
        if applies:
            res.add(f"allocation_{a['id']}", f"Within {a['scope']} budget", total <= a["remaining_cents"],
                    f"{euro(total)} vs {euro(a['remaining_cents'])} left of {euro(a['limit_cents'])}")

    # 6. Profit.
    if unit is not None:
        prof = expected_profit(db, product, settings, unit, prep.quantity, prep.shipping_cents)
        if prof is None:
            prep.expected_profit_cents = None
            res.add("profit", "Expected to be profitable", True,
                    "No resale price known (no completed sales and no expected resale price)", blocking=False)
        else:
            prep.expected_profit_cents = prof["net_profit_cents"]
            per_unit = prof["net_profit_cents"] / prep.quantity
            meets = (per_unit >= settings.min_profit_cents and (prof["margin_pct"] or 0) >= float(settings.min_margin_pct)
                     and (prof["roi_pct"] or 0) >= float(settings.min_roi_pct))
            detail = (f"{euro(prof['net_profit_cents'])} net ({prof['roi_pct']}% ROI) at {euro(prof['resale_cents'])} resale. "
                      f"{prof['basis']}")
            if prof["net_profit_cents"] <= 0:
                res.add("profit", "Expected to be profitable", False, "Expected loss: " + detail)
            else:
                res.add("profit", "Expected to be profitable", True, detail)
                if not meets:
                    res.add("thresholds", "Meets your minimum profit/margin/ROI", False, "Profitable, but below your minimums",
                            blocking=False)

    # 7. Shop rules.
    flags = restriction_flags(shop)
    if "no_resale" in flags:
        res.add("no_resale", "Shop allows resale", False,
                "This shop's terms forbid buying for resale: " + "; ".join(flags["no_resale"]))
    if "business_only" in flags:
        res.add("business_only", "Consumer purchase allowed", False,
                "Business customers only: " + "; ".join(flags["business_only"]) + ". Only continue if you have a business account.",
                blocking=False)
    if "no_automation" in flags:
        res.add("no_automation", "No automation used", True,
                "Shop forbids automated buying. This app never orders for you; you buy manually on the website.", blocking=False)
    if shop.connection_status.value == "unsupported":
        res.add("shop_supported", "Shop can be checked", True, "Manual-link only shop: verify everything on the website yourself.",
                blocking=False)

    prep.checks = res.checks
    prep.checked_at = now
    prep.opportunity_score = evaluate(db, product, settings)["score"]
    if product.is_demo or shop.is_demo:
        prep.is_demo = True
    return res


# ---------- workflow ----------
def active_duplicate(db: Session, product_id: int, shop_id: int, exclude_id: int | None = None) -> PurchasePreparation | None:
    stmt = select(PurchasePreparation).where(PurchasePreparation.product_id == product_id, PurchasePreparation.shop_id == shop_id,
                                             PurchasePreparation.status.in_(ACTIVE_STATUSES))
    if exclude_id is not None:
        stmt = stmt.where(PurchasePreparation.id != exclude_id)
    return db.scalar(stmt.limit(1))


def create_preparation(db: Session, settings: UserSettings, product: Product, shop: Shop, quantity: int,
                       plan_id: int | None = None, note: str | None = None) -> PurchasePreparation:
    dup = active_duplicate(db, product.id, shop.id)
    if dup is not None:
        raise WorkflowError(f"There is already an open purchase (#{dup.id}) for this product at {shop.name}.")
    prep = PurchasePreparation(product_id=product.id, shop_id=shop.id, quantity=quantity, acquisition_plan_id=plan_id,
                               status=PurchaseStatus.detected, status_note=note, is_demo=product.is_demo or shop.is_demo)
    db.add(prep)
    db.flush()
    run_verification(db, prep, settings)
    return prep


def run_verification(db: Session, prep: PurchasePreparation, settings: UserSettings) -> CheckResult:
    if prep.status not in (PurchaseStatus.detected, PurchaseStatus.evaluating, PurchaseStatus.ready_for_review,
                           PurchaseStatus.cart_prepared):
        raise WorkflowError(f"A purchase with status '{prep.status.value}' can't be re-checked.")
    res = verify(db, prep, settings)
    if res.passed:
        if prep.status in (PurchaseStatus.detected, PurchaseStatus.evaluating):
            prep.status = PurchaseStatus.ready_for_review
    else:
        prep.status = PurchaseStatus.evaluating
    return res


def set_status(prep: PurchasePreparation, new: PurchaseStatus, note: str | None = None) -> None:
    allowed = MANUAL_TRANSITIONS.get(prep.status, set())
    if new not in allowed:
        raise WorkflowError(f"Can't go from '{prep.status.value}' to '{new.value}'.")
    prep.status = new
    if note:
        prep.status_note = note


def confirm(db: Session, prep: PurchasePreparation, settings: UserSettings) -> CheckResult:
    """The user decides to buy. Everything is checked again first; it only succeeds if all checks pass."""
    if prep.status not in (PurchaseStatus.ready_for_review, PurchaseStatus.cart_prepared):
        raise WorkflowError("Only a purchase that is ready for review (or in your cart) can be confirmed.")
    previous = prep.status
    res = verify(db, prep, settings)
    if not res.passed:
        prep.status = PurchaseStatus.evaluating
        return res
    prep.status = PurchaseStatus.user_confirmed
    prep.user_confirmed = True
    prep.confirmed_at = utcnow()
    prep.status_note = f"Confirmed by you (was {previous.value.replace('_', ' ')})"
    return res


def register_order(db: Session, prep: PurchasePreparation, quantity: int, unit_price_cents: int, shipping_cents: int,
                   order_reference: str | None, ordered_at: datetime | None) -> PurchaseHistory:
    """The user placed and paid the order on the shop's website and records what they actually paid."""
    if prep.status != PurchaseStatus.user_confirmed or not prep.user_confirmed:
        raise WorkflowError("Confirm the purchase first, then buy it on the shop's website, then register the order.")
    when = ordered_at or utcnow()
    total = unit_price_cents * quantity + shipping_cents
    prep.status = PurchaseStatus.ordered
    prep.ordered_at, prep.order_reference = when, order_reference
    prep.quantity, prep.unit_price_cents, prep.shipping_cents, prep.total_cents = quantity, unit_price_cents, shipping_cents, total
    hist = PurchaseHistory(preparation_id=prep.id, product_id=prep.product_id, shop_id=prep.shop_id, quantity=quantity,
                           unit_price_cents=unit_price_cents, shipping_cents=shipping_cents, total_cents=total,
                           order_reference=order_reference, ordered_at=when, is_demo=prep.is_demo)
    db.add(hist)
    # Deal history: remember the numbers at the moment you bought (once per purchase).
    from app.models import DealDecision, DealRecord
    from app.services.inventory import record_deal
    if db.scalar(select(DealRecord.id).where(DealRecord.preparation_id == prep.id)) is None:
        from app.services.bootstrap import get_or_create_settings
        settings = get_or_create_settings(db)
        deal = record_deal(db, settings, db.get(Product, prep.product_id), DealDecision.bought,
                           reason=f"Ordered {quantity}× via the Purchase Manager", shop_id=prep.shop_id,
                           preparation_id=prep.id, buy_price_cents=unit_price_cents)
        deal.is_demo = deal.is_demo or prep.is_demo
    return hist


