"""Builds the Overview dashboard from the database. Nothing here is invented:
every figure is a query result, and values from modules that don't exist yet are
reported as unavailable instead of as zero."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.database.tenancy import sees_demo, without_demo
from app.models import (
    ConnectionStatus, Notification, PokemonSet, PriceHistory, Product, ScannerLog, ScanResult, Shop, StockSnapshot, StockStatus,
)

# Modules that feed Overview tiles but are built in later phases.
PENDING_MODULES: dict[str, str] = {}


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def latest_snapshots(db: Session) -> list[StockSnapshot]:
    """Most recent snapshot for every (product, shop) pair."""
    latest = (
        select(StockSnapshot.product_id, StockSnapshot.shop_id, func.max(StockSnapshot.observed_at).label("t"))
        .group_by(StockSnapshot.product_id, StockSnapshot.shop_id)
        .subquery()
    )
    return db.scalars(
        select(StockSnapshot).join(
            latest,
            and_(StockSnapshot.product_id == latest.c.product_id, StockSnapshot.shop_id == latest.c.shop_id,
                 StockSnapshot.observed_at == latest.c.t),
        )
    ).all()


def _per_day(db: Session, model, moment, value, since: datetime) -> list[tuple[date, object, int]]:
    """How often each value was seen per (UTC) day, counted by the database."""
    postgres = db.get_bind().dialect.name == "postgresql"
    day = func.date(func.timezone("UTC", moment) if postgres else moment)
    rows = db.execute(select(day, value, func.count()).where(moment >= since, without_demo(db, model)).group_by(day, value))
    return [(d if isinstance(d, date) else date.fromisoformat(d), v, n) for d, v, n in rows]


def build_overview(db: Session, days: int = 30) -> dict:
    now = datetime.now(timezone.utc)
    today = now.date()
    since = now - timedelta(days=days)

    def real(model):
        return without_demo(db, model)

    show_demo = sees_demo(db)
    latest = [s for s in latest_snapshots(db) if show_demo or not s.is_demo]
    in_stock_products = {s.product_id for s in latest if s.stock_status == StockStatus.in_stock}

    counts = {
        "products_total": db.scalar(select(func.count(Product.id)).where(real(Product))),
        "products_monitored": db.scalar(select(func.count(Product.id)).where(Product.is_monitored, real(Product))),
        "shops_total": db.scalar(select(func.count(Shop.id)).where(real(Shop))),
        "shops_active": db.scalar(select(func.count(Shop.id)).where(Shop.connection_status == ConnectionStatus.active, real(Shop))),
        "products_in_stock": len(in_stock_products),
        "sets_total": db.scalar(select(func.count(PokemonSet.id)).where(real(PokemonSet))),
        "unread_alerts": db.scalar(select(func.count(Notification.id)).where(
            Notification.read_at.is_(None), Notification.category.in_(("new_listing", "restock", "price_drop")))),
    }

    upcoming = db.scalars(
        select(PokemonSet).where(PokemonSet.release_date >= today, real(PokemonSet)).order_by(PokemonSet.release_date).limit(8)
    ).all()

    # Price changes: compare each retail observation with the previous one for the same product+shop.
    rows = db.execute(
        select(PriceHistory.product_id, PriceHistory.shop_id, PriceHistory.kind, PriceHistory.price_cents,
               PriceHistory.currency, PriceHistory.observed_at, PriceHistory.source, PriceHistory.is_demo,
               Product.name.label("product_name"), Shop.name.label("shop_name"))
        .join(Product, Product.id == PriceHistory.product_id)
        .outerjoin(Shop, Shop.id == PriceHistory.shop_id)
        .where(PriceHistory.observed_at >= since, real(PriceHistory))
        .order_by(PriceHistory.observed_at)
    ).all()
    last_price: dict[tuple, int] = {}
    changes = []
    for ph in rows:
        key = (ph.product_id, ph.shop_id, ph.kind)
        prev = last_price.get(key)
        if prev is not None and prev != ph.price_cents:
            changes.append({
                "product": ph.product_name, "shop": ph.shop_name, "kind": ph.kind.value,
                "old_price_cents": prev, "new_price_cents": ph.price_cents, "currency": ph.currency,
                "observed_at": _iso(ph.observed_at), "source": ph.source, "is_demo": ph.is_demo,
            })
        last_price[key] = ph.price_cents
    changes = list(reversed(changes))[:10]

    scans = db.execute(
        select(ScannerLog, Shop.name, Product.name)
        .outerjoin(Shop, Shop.id == ScannerLog.shop_id)
        .outerjoin(Product, Product.id == ScannerLog.product_id)
        .where(real(ScannerLog)).order_by(ScannerLog.started_at.desc()).limit(10)
    ).all()

    # Chart: per day, how many product+shop observations were in stock vs. checked.
    stock_by_day: dict[date, dict] = defaultdict(lambda: {"in_stock": 0, "observations": 0})
    for d, state, n in _per_day(db, StockSnapshot, StockSnapshot.observed_at, StockSnapshot.stock_status, since):
        stock_by_day[d]["observations"] += n
        if state == StockStatus.in_stock:
            stock_by_day[d]["in_stock"] += n

    # Chart: per day, average observed retail price (cents) across all products.
    price_by_day: dict[date, list[int]] = defaultdict(list)
    for ph in rows:
        if ph.kind.value == "retail":
            price_by_day[ph.observed_at.date()].append(ph.price_cents)

    # Chart: scanner results per day.
    scan_by_day: dict[date, dict] = defaultdict(lambda: {"success": 0, "error": 0})
    for d, result, n in _per_day(db, ScannerLog, ScannerLog.started_at, ScannerLog.result, since):
        if result in (ScanResult.success, ScanResult.error):
            scan_by_day[d][result.value] += n

    demo_present = show_demo and any(
        db.scalar(select(m.id).where(m.is_demo).limit(1)) for m in
        (Shop, PokemonSet, Product, StockSnapshot, PriceHistory, ScannerLog)
    )
    last_scan = db.scalar(select(func.max(ScannerLog.started_at)).where(real(ScannerLog)))

    from app.services.bootstrap import get_or_create_settings  # local import: scoring imports this module
    from app.services.scoring import evaluate_all
    evaluations = evaluate_all(db, get_or_create_settings(db))
    good = [e for e in evaluations if e["status"] in ("excellent", "interesting")]
    counts["opportunities"] = len(good)
    counts["opportunities_include_demo"] = any(e["is_demo"] for e in good)
    potential = 0
    for e in good:
        p = db.get(Product, e["product_id"])   # already loaded by evaluate_all
        potential += e["scenarios"]["normal"]["net_profit_per_unit_cents"] * max(p.desired_quantity or 1, 1)
    counts["potential_profit_cents"] = potential

    from app.models import ACTIVE_STATUSES, PurchasePreparation, PurchaseStatus
    from app.services.purchasing import budget_status
    counts["purchases_active"] = db.scalar(select(func.count(PurchasePreparation.id))
                                           .where(PurchasePreparation.status.in_(ACTIVE_STATUSES)))
    counts["purchases_ready"] = db.scalar(select(func.count(PurchasePreparation.id)).where(
        PurchasePreparation.status.in_((PurchaseStatus.ready_for_review, PurchaseStatus.user_confirmed))))
    budget = budget_status(db, get_or_create_settings(db))
    counts["budget_remaining_cents"] = budget["remaining_cents"]
    counts["budget_total_cents"] = budget["total_cents"]
    from app.services.inventory import inventory, monthly
    inv = inventory(db, get_or_create_settings(db))["summary"]
    counts["units_on_hand"] = inv["units_on_hand"]
    counts["inventory_cost_cents"] = inv["cost_on_hand_cents"]
    counts["inventory_value_cents"] = inv["market_value_cents"]
    this_month = next((m for m in monthly(db, 1) if m["month"] == now.strftime("%Y-%m")), None)
    counts["profit_month_cents"] = this_month["realized_profit_cents"] if this_month else 0
    counts["revenue_month_cents"] = this_month["revenue_cents"] if this_month else 0

    return {
        "generated_at": now.isoformat(),
        "demo_data_present": demo_present,
        "last_scan_at": _iso(last_scan),
        "counts": counts,
        "pending_modules": PENDING_MODULES,
        "upcoming_releases": [
            {"id": s.id, "name": s.name, "code": s.code, "language": s.language,
             "release_date": s.release_date.isoformat(), "days_until": (s.release_date - today).days,
             "is_demo": s.is_demo}
            for s in upcoming
        ],
        "recent_price_changes": changes,
        "recent_scans": [
            {"id": log.id, "shop": shop, "product": product, "result": log.result.value,
             "message": log.message, "started_at": _iso(log.started_at), "is_demo": log.is_demo}
            for log, shop, product in scans
        ],
        "charts": {
            "stock_availability": [
                {"date": d.isoformat(), **v} for d, v in sorted(stock_by_day.items())
            ],
            "average_retail_price": [
                {"date": d.isoformat(), "avg_price_cents": round(sum(v) / len(v)), "observations": len(v)}
                for d, v in sorted(price_by_day.items())
            ],
            "scanner_activity": [{"date": d.isoformat(), **v} for d, v in sorted(scan_by_day.items())],
        },
    }
