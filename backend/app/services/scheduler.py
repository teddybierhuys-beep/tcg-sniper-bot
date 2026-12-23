"""Background jobs. Each job opens its own DB session and never crashes the scheduler."""
import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.database.session import SessionLocal
from app.database.tenancy import scoped
from app.scanners.http import PoliteClient
from app.scanners.runner import scan_due_shops, scan_lock
from app.services.releases import activate_due

log = logging.getLogger(__name__)
scheduler = BackgroundScheduler(timezone="UTC")


def _for_each_workspace(db, job, only: set[int] | None = None) -> None:
    """Run job(db) once per business, with the session scoped to that business. One business's
    failure never stops the others."""
    from sqlalchemy import select

    from app.models import Workspace
    from app.services.billing import has_access
    for ws in db.scalars(select(Workspace).order_by(Workspace.id)).all():
        if (only is not None and ws.id not in only) or not has_access(ws):
            continue
        try:
            with scoped(db, ws.id):
                job(db)
        except Exception:
            db.rollback()
            log.exception("Job %s failed for workspace %s", getattr(job, "__name__", job), ws.id)


def _release_activation_job() -> None:
    try:
        with SessionLocal() as db:
            ids = activate_due(db)
            if ids:
                log.info("Activated release schedules: %s", ids)
    except Exception:  # isolate failures: log and keep the scheduler running
        log.exception("Release activation job failed")


def _scan_job() -> None:
    if not scan_lock.acquire(blocking=False):
        return  # a scan is already running
    from app.services.discovery import discover_due
    client = PoliteClient()  # one client: the per-shop waiting time covers scans and sitemap reads together
    try:
        with SessionLocal() as db:
            events = sum(r.events for r in scan_due_shops(db, client))
            events += discover_due(db, client)
        if events:
            _telegram_job()  # send right away instead of waiting for the next minute
    except Exception:
        log.exception("Scan job failed")
    finally:
        client.close()
        scan_lock.release()


def _telegram_job() -> None:
    from app.services.bootstrap import get_or_create_settings
    from app.services.telegram import deliver_pending
    try:
        with SessionLocal() as db:
            _for_each_workspace(db, lambda d: deliver_pending(d, get_or_create_settings(d)))
    except Exception:
        log.exception("Telegram job failed")


def _opportunity_job() -> None:
    from app.services.alerts import check_opportunities
    try:
        with SessionLocal() as db:
            _for_each_workspace(db, check_opportunities)
    except Exception:
        log.exception("Opportunity alert job failed")


def _whatnot_job() -> None:
    from sqlalchemy import select

    from app.models import WhatnotConnection, Workspace
    from app.services.plans import limits
    from app.services.whatnot_sync import run_sync

    def one(db):
        result = run_sync(db)
        if result and result.get("error"):
            log.warning("Whatnot sync: %s", result["error"])
    try:
        with SessionLocal() as db:
            # Automatic syncing is a Plus and Max feature: a business that moved to Basic keeps its data,
            # but its orders are no longer fetched automatically.
            ids = set(db.scalars(select(WhatnotConnection.workspace_id)))
            ids = {w.id for w in db.scalars(select(Workspace).where(Workspace.id.in_(ids))) if limits(w)["connections"]}
            _for_each_workspace(db, one, only=ids)
    except Exception:
        log.exception("Whatnot sync job failed")


LOG_DAYS = 90


def _cleanup_job() -> None:
    """Keep the small database from filling up: remove scanner log lines older than three months, and
    logins and password links that have expired. Prices and stock history stay. Waiting-list entries are
    deleted after the period promised in the privacy statement."""
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import delete

    from app.models import LoginLink, ScannerLog, UserSession
    from app.services.privacy import purge_old_waitlist
    now = datetime.now(timezone.utc)
    try:
        with SessionLocal() as db:
            removed = [db.execute(delete(model).where(moment < limit)).rowcount for model, moment, limit in (
                (ScannerLog, ScannerLog.started_at, now - timedelta(days=LOG_DAYS)),
                (UserSession, UserSession.expires_at, now), (LoginLink, LoginLink.expires_at, now))]
            removed.append(purge_old_waitlist(db, now))
            db.commit()
        log.info("Clean-up removed %s old log lines, %s logins, %s links and %s waiting-list entries", *removed)
    except Exception:
        log.exception("Clean-up job failed")


def start_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(_release_activation_job, "interval", minutes=1, id="release_activation",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(_scan_job, "interval", minutes=1, id="stock_scan",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(_opportunity_job, "interval", minutes=15, id="opportunity_alerts",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(_whatnot_job, "interval", minutes=15, id="whatnot_sync",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(_telegram_job, "interval", minutes=1, id="telegram",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(_cleanup_job, "cron", hour=3, minute=30, id="cleanup",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.start()
    log.info("Scheduler started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
