"""Privacy (AVG/GDPR): really deleting a business, and how long data is kept after someone stops.

The public promises are in app/legal/privacy.md; keep the periods there equal to the ones here."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.base import Base
from app.database.tenancy import set_workspace
from app.models import User, WaitlistEntry, Workspace
from app.services import billing


def remove_waitlist_entries(db: Session, where) -> int:
    """Delete waiting-list entries. People they brought in stay on the list (the caller commits)."""
    ids = list(db.scalars(select(WaitlistEntry.id).where(where)))
    if ids:
        db.execute(update(WaitlistEntry).where(WaitlistEntry.referred_by_id.in_(ids)).values(referred_by_id=None),
                   execution_options={"synchronize_session": False})
        db.execute(delete(WaitlistEntry).where(WaitlistEntry.id.in_(ids)), execution_options={"synchronize_session": False})
    return len(ids)


def waitlist_entries_of(db: Session, workspace_id: int) -> list[WaitlistEntry]:
    """What the waiting list knows about the people of this business."""
    return list(db.scalars(select(WaitlistEntry).where(_waitlist_of(workspace_id))))


def _waitlist_of(workspace_id: int):
    emails = select(func.lower(User.__table__.c.email)).where(
        User.__table__.c.workspace_id == workspace_id, User.__table__.c.email.is_not(None))
    return or_(WaitlistEntry.converted_workspace_id == workspace_id, WaitlistEntry.email.in_(emails))


def purge_old_waitlist(db: Session, now: datetime | None = None) -> int:
    limit = (now or datetime.now(timezone.utc)) - timedelta(days=get_settings().waitlist_retention_days)
    return remove_waitlist_entries(db, WaitlistEntry.consent_at < limit)


def access_ended_at(ws: Workspace, now: datetime | None = None) -> datetime | None:
    """When this business's trial or subscription ended; None while it still has access."""
    if billing.has_access(ws, now):
        return None
    ends = [billing._aware(d) for d in (ws.trial_ends_at, ws.paid_until) if d]
    return max(ends) if ends else billing._aware(ws.created_at)


def delete_after(ws: Workspace, now: datetime | None = None) -> datetime | None:
    """The date from which a business that stopped has to be deleted."""
    ended = access_ended_at(ws, now)
    return ended + timedelta(days=get_settings().inactive_retention_days) if ended else None


def delete_workspace(db: Session, wid: int) -> None:
    """Delete a business and everything it stored, in dependency order (children first), so it works on
    every database. Commits."""
    db.expunge_all()
    set_workspace(db, None)
    remove_waitlist_entries(db, _waitlist_of(wid))   # before the users: it looks up their addresses
    for t in (t for t in reversed(Base.metadata.sorted_tables) if "workspace_id" in t.c):
        if t.name == "users":
            user_ids = select(t.c.id).where(t.c.workspace_id == wid)
            for child in ("user_sessions", "login_links"):
                ct = Base.metadata.tables[child]
                db.execute(delete(ct).where(ct.c.user_id.in_(user_ids)))
        db.execute(delete(t).where(t.c.workspace_id == wid))
    db.execute(delete(Workspace.__table__).where(Workspace.__table__.c.id == wid))
    db.commit()
