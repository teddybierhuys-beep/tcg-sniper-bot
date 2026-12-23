"""Customer overview for the app owner (people in the platform workspace only)."""
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_platform_admin
from app.database.session import get_db
from app.database.tenancy import scoped
from app.models import PurchaseHistory, SaleRecord, TermsAcceptance, User, UserSession, WhatnotConnection, Workspace
from app.services import billing, privacy, terms

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_platform_admin)])

log = logging.getLogger(__name__)


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def _counts(db: Session, model, col) -> dict[int, int]:
    return dict(db.execute(select(col, func.count()).select_from(model).group_by(col)).all())


@router.get("/workspaces")
def workspaces(db: Session = Depends(get_db)):
    with scoped(db, None):   # this overview looks across all businesses
        users = _counts(db, User, User.workspace_id)
        lots = _counts(db, PurchaseHistory, PurchaseHistory.workspace_id)
        sales = _counts(db, SaleRecord, SaleRecord.workspace_id)
        whatnot = set(db.scalars(select(WhatnotConnection.workspace_id)))
        last_login = dict(db.execute(select(User.workspace_id, func.max(UserSession.created_at))
                                     .join(UserSession, UserSession.user_id == User.id).group_by(User.workspace_id)).all())
        owners = dict(db.execute(select(User.workspace_id, func.coalesce(User.email, User.username))
                                 .where(User.is_owner.is_(True)).order_by(User.id.desc())).all())
        agreed = {wid: (version, at) for wid, version, at in db.execute(   # latest agreement by the owner
            select(TermsAcceptance.workspace_id, TermsAcceptance.version, TermsAcceptance.accepted_at)
            .join(User, User.id == TermsAcceptance.user_id).where(User.is_owner.is_(True))
            .order_by(TermsAcceptance.accepted_at)).all()}
        rows = db.scalars(select(Workspace).order_by(Workspace.id)).all()
        return {"billing_enabled": billing.billing_enabled(), "legal_missing": terms.missing_details(),
                "terms_version": terms.TERMS_VERSION, "workspaces": [{
            "id": w.id, "name": w.name, "owner": owners.get(w.id), "is_platform": w.is_platform, "plan": w.plan,
            "status": w.status, "has_access": billing.has_access(w), "created_at": _iso(w.created_at),
            "trial_ends_at": _iso(w.trial_ends_at), "paid_until": _iso(w.paid_until),
            "users": users.get(w.id, 0), "purchases": lots.get(w.id, 0), "sales": sales.get(w.id, 0),
            "whatnot_connected": w.id in whatnot, "last_login_at": _iso(last_login.get(w.id)),
            "terms_version": agreed.get(w.id, (None, None))[0], "terms_accepted_at": _iso(agreed.get(w.id, (None, None))[1]),
            "ai": billing.ai_allowance(w), "delete_after": _iso(privacy.delete_after(w)),
        } for w in rows]}


class WorkspaceUpdate(BaseModel):
    plan: str | None = Field(default=None, pattern=r"^(trial|basic|pro|max|free)$")
    extend_trial_days: int | None = Field(default=None, ge=1, le=365)


@router.put("/workspaces/{workspace_id}")
def update_workspace(workspace_id: int, body: WorkspaceUpdate, db: Session = Depends(get_db)):
    """E.g. give a friend free use, or a few extra trial days."""
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Klant niet gevonden.")
    if ws.is_platform:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Je eigen bedrijf is altijd gratis.")
    if body.plan:
        ws.plan = body.plan
    if body.extend_trial_days:
        now = datetime.now(timezone.utc)
        start = ws.trial_ends_at if ws.trial_ends_at and billing._aware(ws.trial_ends_at) > now else now
        ws.trial_ends_at = billing._aware(start) + timedelta(days=body.extend_trial_days)
        ws.plan = "trial" if ws.plan not in ("basic", "pro", "max", "free") else ws.plan
    db.commit()
    return {"ok": True}


class DeleteWorkspaceIn(BaseModel):
    confirm_name: str = Field(max_length=120)


@router.post("/workspaces/{workspace_id}/delete")
def delete_workspace(workspace_id: int, body: DeleteWorkspaceIn, db: Session = Depends(get_db)):
    """Delete a customer for good: they asked for it, or stopped longer ago than we may keep their data."""
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Klant niet gevonden.")
    if ws.is_platform:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Je eigen bedrijf kun je hier niet verwijderen.")
    if body.confirm_name.strip() != ws.name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Typ de naam van het bedrijf precies over om te bevestigen.")
    try:
        billing.cancel(db, ws)
    except billing.BillingError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e) + " De klant is niet verwijderd.") from e
    privacy.delete_workspace(db, workspace_id)
    log.info("Workspace %s deleted by the app owner", workspace_id)
    return {"ok": True}
