"""Customer overview for the app owner (people in the platform workspace only)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_platform_admin
from app.database.session import get_db
from app.database.tenancy import scoped
from app.models import PurchaseHistory, SaleRecord, User, UserSession, WhatnotConnection, Workspace
from app.services import billing

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_platform_admin)])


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
        rows = db.scalars(select(Workspace).order_by(Workspace.id)).all()
        return {"billing_enabled": billing.billing_enabled(), "workspaces": [{
            "id": w.id, "name": w.name, "owner": owners.get(w.id), "is_platform": w.is_platform, "plan": w.plan,
            "status": w.status, "has_access": billing.has_access(w), "created_at": _iso(w.created_at),
            "trial_ends_at": _iso(w.trial_ends_at), "paid_until": _iso(w.paid_until),
            "users": users.get(w.id, 0), "purchases": lots.get(w.id, 0), "sales": sales.get(w.id, 0),
            "whatnot_connected": w.id in whatnot, "last_login_at": _iso(last_login.get(w.id)),
            "ai": billing.ai_allowance(w),
        } for w in rows]}


class WorkspaceUpdate(BaseModel):
    plan: str | None = Field(default=None, pattern=r"^(trial|basic|pro|free)$")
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
        ws.plan = "trial" if ws.plan not in ("basic", "pro", "free") else ws.plan
    db.commit()
    return {"ok": True}
