"""Background jobs. Each job opens its own DB session and never crashes the scheduler."""
import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.database.session import SessionLocal
from app.scanners.http import PoliteClient
from app.scanners.runner import scan_due_shops, scan_lock
from app.services.releases import activate_due

log = logging.getLogger(__name__)
scheduler = BackgroundScheduler(timezone="UTC")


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
            deliver_pending(db, get_or_create_settings(db))
    except Exception:
        log.exception("Telegram job failed")


def _opportunity_job() -> None:
    from app.services.alerts import check_opportunities
    try:
        with SessionLocal() as db:
            check_opportunities(db)
    except Exception:
        log.exception("Opportunity alert job failed")


def _whatnot_job() -> None:
    from app.services.whatnot_sync import run_sync
    try:
        with SessionLocal() as db:
            result = run_sync(db)
            if result and result.get("error"):
                log.warning("Whatnot sync: %s", result["error"])
    except Exception:
        log.exception("Whatnot sync job failed")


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
    scheduler.start()
    log.info("Scheduler started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
