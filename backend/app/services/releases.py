"""Release schedules: automatic activation of monitoring before a release."""
import logging
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.tenancy import current_workspace, is_platform, scoped
from app.models import PokemonSet, Product, ProductWatchlist, ReleaseSchedule, ScheduleStatus, Workspace
from app.services.plans import limits

log = logging.getLogger(__name__)


def default_monitoring_start(release_date: date, tz: str = "Europe/Amsterdam") -> datetime:
    """Default rule from the brief: start monitoring one day before release, at midnight local time."""
    local = datetime.combine(release_date - timedelta(days=1), time(0, 0), tzinfo=ZoneInfo(tz))
    return local.astimezone(timezone.utc)


def ensure_schedule(db: Session, pset: PokemonSet) -> ReleaseSchedule:
    if pset.schedule is None:
        pset.schedule = ReleaseSchedule(
            monitoring_start_at=default_monitoring_start(pset.release_date) if pset.release_date else None)
        db.flush()
    return pset.schedule


def _that_fit(db: Session, watches: list[ProductWatchlist]) -> list[ProductWatchlist]:
    """The switched-off links that may be switched on within the business's plan."""
    ws = db.get(Workspace, current_workspace(db)) if current_workspace(db) else None
    limit = limits(ws)["watches"] if ws else None
    if limit is None:
        return watches
    active = db.scalar(select(func.count(ProductWatchlist.id)).where(ProductWatchlist.is_active)) or 0
    return watches[:max(limit - active, 0)]


def _set_monitoring(db: Session, set_id: int, on: bool) -> int:
    """Switch monitoring for the products selected for this release (monitor_on_release): this
    business's watch lists, and the shared product's "monitored" flag (switched off only when no
    business still watches it)."""
    products = db.scalars(select(Product).where(Product.set_id == set_id, Product.monitor_on_release)).all()
    ids = [p.id for p in products]
    watches = db.scalars(select(ProductWatchlist).where(ProductWatchlist.product_id.in_(ids))
                         .order_by(ProductWatchlist.id)).all()
    if on:
        watches = _that_fit(db, [w for w in watches if not w.is_active])
    for w in watches:
        w.is_active = on
    db.flush()
    with scoped(db, None):
        still_watched = set(db.scalars(select(ProductWatchlist.product_id).where(
            ProductWatchlist.product_id.in_(ids), ProductWatchlist.is_active)).all())
    wid = current_workspace(db)
    customer = wid is not None and not is_platform(db, wid)
    for p in products:
        if on or not (customer and p.workspace_id is None):   # a customer never switches a shared product off
            p.is_monitored = on or p.id in still_watched
    return len(products)


def activate(db: Session, schedule: ReleaseSchedule, now: datetime | None = None) -> int:
    schedule.status = ScheduleStatus.active
    schedule.activated_at = now or datetime.now(timezone.utc)
    count = _set_monitoring(db, schedule.set_id, True)
    from app.services.alerts import release_started
    pset = db.get(PokemonSet, schedule.set_id)
    release_started(db, schedule.set_id, pset.name if pset else "set", count, schedule.id, bool(pset and pset.is_demo))
    db.commit()
    log.info("Release schedule %s activated: monitoring %d products", schedule.id, count)
    return count


def pause(db: Session, schedule: ReleaseSchedule) -> int:
    schedule.status = ScheduleStatus.paused
    count = _set_monitoring(db, schedule.set_id, False)
    db.commit()
    return count


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def activate_due(db: Session, now: datetime | None = None) -> list[int]:
    """Activate every planned, auto-activating schedule whose start time has passed."""
    now = now or datetime.now(timezone.utc)
    due = db.scalars(select(ReleaseSchedule).where(
        ReleaseSchedule.status == ScheduleStatus.planned,
        ReleaseSchedule.auto_activate,
        ReleaseSchedule.monitoring_start_at.is_not(None),
    )).all()
    activated = []
    for s in due:
        if _aware(s.monitoring_start_at) <= now:
            with scoped(db, s.workspace_id):   # each schedule belongs to one business
                activate(db, s, now)
            activated.append(s.id)
    return activated
