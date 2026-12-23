from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.common import get_or_404
from app.api.deps import get_current_user
from app.database.tenancy import without_demo
from app.database.session import get_db
from app.models import PokemonSet, Product, ProductWatchlist, ScheduleStatus
from app.schemas.catalog import ScheduleIn, ScheduleOut
from app.services import releases as svc

router = APIRouter(prefix="/api/releases", tags=["releases"], dependencies=[Depends(get_current_user)])


def _release(s: PokemonSet, today: date) -> dict:
    sched = s.schedule
    days = (s.release_date - today).days if s.release_date else None
    return {
        "set_id": s.id, "name": s.name, "code": s.code, "language": s.language, "region": s.region,
        "release_date": s.release_date, "days_until": days, "status": s.status.value, "is_demo": s.is_demo,
        "schedule": ScheduleOut.model_validate(sched) if sched else None,
        "release_soon": bool(sched and days is not None and 0 <= days <= sched.notify_days_before),
        "products": [
            {"id": p.id, "name": p.name, "language": p.language, "variant": p.variant,
             "category": p.category.name if p.category else None,
             "target_price_cents": p.target_price_cents, "max_price_cents": p.max_price_cents,
             "max_quantity": p.max_quantity, "is_monitored": p.is_monitored,
             "monitor_on_release": p.monitor_on_release, "own": p.workspace_id is not None,
             "shops": [{"watch_id": w.id, "shop": w.shop.name, "is_active": w.is_active} for w in p.watchlists]}
            for p in sorted(s.products, key=lambda p: (p.priority, p.name))
        ],
    }


def _load(db: Session, set_id: int) -> PokemonSet:
    get_or_404(db, PokemonSet, set_id, "Set")
    return db.scalar(select(PokemonSet).where(PokemonSet.id == set_id).options(
        selectinload(PokemonSet.schedule),
        selectinload(PokemonSet.products).selectinload(Product.watchlists).selectinload(ProductWatchlist.shop),
        selectinload(PokemonSet.products).selectinload(Product.category)))


@router.get("")
def list_releases(include_past: bool = False, db: Session = Depends(get_db)) -> list[dict]:
    today = datetime.now(timezone.utc).date()
    stmt = select(PokemonSet).where(PokemonSet.release_date.is_not(None), without_demo(db, PokemonSet)).options(
        selectinload(PokemonSet.schedule),
        selectinload(PokemonSet.products).selectinload(Product.watchlists).selectinload(ProductWatchlist.shop),
        selectinload(PokemonSet.products).selectinload(Product.category),
    ).order_by(PokemonSet.release_date)
    if not include_past:
        stmt = stmt.where(PokemonSet.release_date >= today)
    return [_release(s, today) for s in db.scalars(stmt).all()]


@router.put("/{set_id}/schedule")
def update_schedule(set_id: int, body: ScheduleIn, db: Session = Depends(get_db)) -> dict:
    s = _load(db, set_id)
    sched = svc.ensure_schedule(db, s)
    for k, v in body.model_dump().items():
        setattr(sched, k, v)
    db.commit()
    svc.activate_due(db)  # a start time in the past activates straight away
    return _release(_load(db, set_id), datetime.now(timezone.utc).date())


@router.post("/{set_id}/activate")
def activate_now(set_id: int, db: Session = Depends(get_db)) -> dict:
    s = _load(db, set_id)
    count = svc.activate(db, svc.ensure_schedule(db, s))
    return {"activated_products": count}


@router.post("/{set_id}/pause")
def pause(set_id: int, db: Session = Depends(get_db)) -> dict:
    s = _load(db, set_id)
    return {"paused_products": svc.pause(db, svc.ensure_schedule(db, s))}


@router.post("/{set_id}/resume")
def resume(set_id: int, db: Session = Depends(get_db)) -> dict:
    """Back to 'planned'; activates immediately if the start time has already passed."""
    s = _load(db, set_id)
    sched = svc.ensure_schedule(db, s)
    sched.status = ScheduleStatus.planned
    db.commit()
    activated = sched.id in svc.activate_due(db)
    return {"status": sched.status.value, "activated": activated}
