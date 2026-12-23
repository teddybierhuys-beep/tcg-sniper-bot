from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.registry import ADAPTERS, list_adapters
from app.api.common import get_or_404
from app.api.deps import get_current_user, require_platform_admin
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.database.tenancy import scoped, without_demo
from app.models import (
    ConnectionStatus, MonitoringMethod, Notification, Product, ProductWatchlist, ScannerLog, Shop, StockSnapshot,
)
from app.scanners.http import PoliteClient
from app.scanners.runner import scan_lock, scan_shop, scan_targets, scanner_state
from app.services.scheduler import scheduler

router = APIRouter(prefix="/api", tags=["scanner"], dependencies=[Depends(get_current_user)])


class ScannerSettingsIn(BaseModel):
    adapter_key: str | None = None
    automation_permitted: bool = False
    scan_interval_minutes: int = Field(default=30, ge=1, le=1440)


def _iso(dt):
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _shop_status(db: Session, s: Shop) -> dict:
    state, why = scanner_state(s)
    return {
        "shop_id": s.id, "name": s.name, "state": state, "explanation": why,
        "monitoring_method": s.monitoring_method.value, "connection_status": s.connection_status.value,
        "adapter_key": s.adapter_key, "automation_permitted": s.automation_permitted,
        "terms_checked_at": _iso(s.terms_checked_at), "scan_interval_minutes": s.scan_interval_minutes,
        "next_scan_at": _iso(s.next_scan_at), "last_successful_scan_at": _iso(s.last_successful_scan_at),
        "last_error": s.last_error, "consecutive_failures": s.consecutive_failures,
        "targets": len(scan_targets(db, s.id)), "is_demo": s.is_demo,
    }


@router.get("/scanner/status")
def scanner_status(db: Session = Depends(get_db)) -> dict:
    shops = db.scalars(select(Shop).where(without_demo(db, Shop)).order_by(Shop.name)).all()
    return {
        "scheduler_running": scheduler.running,
        "min_interval_minutes": get_settings().scanner_min_interval_minutes,
        "adapters": [a.__dict__ for a in list_adapters()],
        "shops": [_shop_status(db, s) for s in shops],
    }


@router.put("/scanner/shops/{shop_id}", dependencies=[Depends(require_platform_admin)])
def update_scanner_settings(shop_id: int, body: ScannerSettingsIn, db: Session = Depends(get_db)) -> dict:
    s = get_or_404(db, Shop, shop_id, "Winkel")
    cfg = get_settings()
    if body.adapter_key and body.adapter_key not in ADAPTERS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Onbekende leesmethode.")
    if body.scan_interval_minutes < cfg.scanner_min_interval_minutes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"Kies minstens {cfg.scanner_min_interval_minutes} minuten tussen twee controles.")
    if body.automation_permitted and not s.terms_checked_at:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Vul eerst bij Winkels in wanneer je de voorwaarden hebt nagekeken.")
    if body.automation_permitted and s.connection_status == ConnectionStatus.unsupported:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Bij deze winkel staat dat automatisch controleren niet mag. Pas dat eerst aan als de voorwaarden zijn veranderd.")
    s.adapter_key = body.adapter_key
    s.automation_permitted = body.automation_permitted
    s.scan_interval_minutes = body.scan_interval_minutes
    if body.adapter_key and s.monitoring_method.value == "manual":
        s.monitoring_method = MonitoringMethod(ADAPTERS[body.adapter_key].info.method)
    db.commit()
    return _shop_status(db, s)


@router.post("/scanner/shops/{shop_id}/pause", dependencies=[Depends(require_platform_admin)])
def pause_shop(shop_id: int, db: Session = Depends(get_db)) -> dict:
    s = get_or_404(db, Shop, shop_id, "Winkel")
    if s.connection_status == ConnectionStatus.unsupported:
        raise HTTPException(status.HTTP_409_CONFLICT, "Deze winkel wordt niet automatisch gecontroleerd.")
    s.connection_status = ConnectionStatus.paused
    db.commit()
    return _shop_status(db, s)


@router.post("/scanner/shops/{shop_id}/resume", dependencies=[Depends(require_platform_admin)])
def resume_shop(shop_id: int, db: Session = Depends(get_db)) -> dict:
    """Resume after a pause or error. Starts a fresh failure count; scans at the next tick."""
    s = get_or_404(db, Shop, shop_id, "Winkel")
    if s.connection_status not in (ConnectionStatus.paused, ConnectionStatus.error):
        raise HTTPException(status.HTTP_409_CONFLICT, "Deze winkel is niet gepauzeerd.")
    s.connection_status = ConnectionStatus.active if s.last_successful_scan_at else ConnectionStatus.unverified
    s.consecutive_failures = 0
    s.next_scan_at = None
    db.commit()
    return _shop_status(db, s)


@router.post("/scanner/shops/{shop_id}/scan")
@limiter.limit("6/minute")
def scan_now(request: Request, shop_id: int, db: Session = Depends(get_db)) -> dict:
    s = get_or_404(db, Shop, shop_id, "Winkel")
    state, why = scanner_state(s)
    if state in ("unsupported", "paused"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Controleren kan nu niet. {why}")
    if not scan_lock.acquire(timeout=1):
        raise HTTPException(status.HTTP_409_CONFLICT, "Er loopt al een controle. Probeer het over een minuut opnieuw.")
    client = PoliteClient()
    try:
        if s.connection_status == ConnectionStatus.error:
            s.connection_status = ConnectionStatus.unverified  # explicit user retry
        with scoped(db, None):   # one check serves, and alerts, every business that follows the page
            summary = scan_shop(db, s, client)
    finally:
        client.close()
        scan_lock.release()
    return {"summary": summary.__dict__, "shop": _shop_status(db, s)}


@router.get("/scanner/logs")
def scanner_logs(db: Session = Depends(get_db), shop_id: int | None = None,
                 limit: int = Query(default=50, ge=1, le=500)) -> list[dict]:
    stmt = (select(ScannerLog, Shop.name, Product.name).outerjoin(Shop, Shop.id == ScannerLog.shop_id)
            .outerjoin(Product, Product.id == ScannerLog.product_id)
            .where(without_demo(db, ScannerLog)).order_by(ScannerLog.started_at.desc()).limit(limit))
    if shop_id is not None:
        stmt = stmt.where(ScannerLog.shop_id == shop_id)
    return [{"id": l.id, "shop": sn, "product": pn, "result": l.result.value, "message": l.message,
             "http_status": l.http_status, "duration_ms": l.duration_ms, "started_at": _iso(l.started_at),
             "is_demo": l.is_demo} for l, sn, pn in db.execute(stmt).all()]


@router.get("/stock")
def live_stock(db: Session = Depends(get_db)) -> list[dict]:
    """Every product-shop link with its latest observation."""
    rows = db.execute(select(ProductWatchlist, Product, Shop).join(Product, Product.id == ProductWatchlist.product_id)
                      .join(Shop, Shop.id == ProductWatchlist.shop_id).order_by(Product.priority, Product.name, Shop.name)).all()
    counts = {(pid, sid): n for pid, sid, n in db.execute(
        select(StockSnapshot.product_id, StockSnapshot.shop_id, func.count()).group_by(
            StockSnapshot.product_id, StockSnapshot.shop_id))}
    # The last two checks of every link in one question, instead of one question per link.
    nr = func.row_number().over(partition_by=(StockSnapshot.product_id, StockSnapshot.shop_id),
                                order_by=(StockSnapshot.observed_at.desc(), StockSnapshot.id.desc())).label("nr")
    numbered = select(StockSnapshot.id, nr).subquery()
    newest: dict[tuple[int, int], list[StockSnapshot]] = {}
    for snap in db.scalars(select(StockSnapshot).join(numbered, numbered.c.id == StockSnapshot.id)
                           .where(numbered.c.nr <= 2).order_by(numbered.c.nr)):
        newest.setdefault((snap.product_id, snap.shop_id), []).append(snap)
    out = []
    for w, p, s in rows:
        snaps = newest.get((p.id, s.id), [])
        last = snaps[0] if snaps else None
        prev = snaps[1] if len(snaps) > 1 else None
        state, why = scanner_state(s)
        out.append({
            "watch_id": w.id, "product_id": p.id, "product": p.name, "language": p.language, "shop_id": s.id,
            "shop": s.name, "product_url": w.product_url, "watch_active": w.is_active, "product_monitored": p.is_monitored,
            "max_price_cents": p.max_price_cents, "target_price_cents": p.target_price_cents,
            "scanner_state": state, "scanner_explanation": why, "automatic": state not in ("unsupported",),
            "stock_status": last.stock_status.value if last else None,
            "previous_status": prev.stock_status.value if prev else None,
            "price_cents": last.price_cents if last else None,
            "previous_price_cents": prev.price_cents if prev else None,
            "observed_at": _iso(last.observed_at) if last else None, "source": last.source if last else None,
            "observations": counts.get((p.id, s.id), 0), "is_demo": bool(last and last.is_demo) or p.is_demo,
        })
    return out


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), limit: int = Query(default=30, ge=1, le=200),
                  category: str | None = Query(default=None, max_length=40), unread: bool = False) -> list[dict]:
    stmt = (select(Notification, Product.name, Shop.name)
            .outerjoin(Product, Product.id == Notification.product_id)
            .outerjoin(Shop, Shop.id == Notification.shop_id)
            .order_by(Notification.created_at.desc()).limit(limit))
    if category:
        stmt = stmt.where(Notification.category == category)
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = db.execute(stmt).all()
    return [{"id": n.id, "category": n.category, "title": n.title, "body": n.body, "url": n.url,
             "product": pn, "shop": sn, "created_at": _iso(n.created_at), "sent_at": _iso(n.sent_at),
             "read_at": _iso(n.read_at), "is_demo": n.is_demo} for n, pn, sn in rows]


@router.get("/notifications/unread-count")
def unread_count(db: Session = Depends(get_db)) -> dict:
    """For the number next to the bell. Same kinds of alerts as the tile on the overview."""
    return {"unread": db.scalar(select(func.count(Notification.id)).where(
        Notification.read_at.is_(None), Notification.category.in_(("new_listing", "restock", "price_drop"))))}


@router.post("/notifications/{notification_id}/read", status_code=204)
def mark_read(notification_id: int, db: Session = Depends(get_db)) -> None:
    n = get_or_404(db, Notification, notification_id, "Melding")
    if n.read_at is None:
        n.read_at = datetime.now(timezone.utc)
        db.commit()


@router.post("/notifications/read-all")
def mark_all_read(db: Session = Depends(get_db)) -> dict:
    now = datetime.now(timezone.utc)
    count = 0
    for n in db.scalars(select(Notification).where(Notification.read_at.is_(None))):
        n.read_at = now
        count += 1
    db.commit()
    return {"marked": count}
