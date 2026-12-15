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
    client = PoliteClient()
    try:
        with SessionLocal() as db:
            scan_due_shops(db, client)
    except Exception:
        log.exception("Scan job failed")
    finally:
        client.close()
        scan_lock.release()


def start_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(_release_activation_job, "interval", minutes=1, id="release_activation",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(_scan_job, "interval", minutes=1, id="stock_scan",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.start()
    log.info("Scheduler started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
