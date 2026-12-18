"""Feedback: businesses send ideas and problems; the app owner reads and answers them in /beheer."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_platform_admin
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.database.tenancy import scoped
from app.models import Feedback, User, Workspace

router = APIRouter(prefix="/api", tags=["feedback"])


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def _out(f: Feedback, extra: dict | None = None) -> dict:
    return {"id": f.id, "kind": f.kind, "message": f.message, "page": f.page, "status": f.status, "reply": f.reply,
            "created_at": _iso(f.created_at), "handled_at": _iso(f.handled_at), **(extra or {})}


class FeedbackIn(BaseModel):
    kind: str = Field(pattern=r"^(idea|problem|question|other)$")
    message: str = Field(min_length=3, max_length=4000)
    page: str | None = Field(default=None, max_length=200)


@router.post("/feedback", status_code=201)
@limiter.limit("10/hour")
def send_feedback(request: Request, body: FeedbackIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    f = Feedback(user_id=user.id, kind=body.kind, message=body.message.strip(), page=body.page)
    db.add(f)
    db.commit()
    return _out(f)


@router.get("/feedback")
def my_feedback(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """What this business sent, with the app owner's answers."""
    return [_out(f) for f in db.scalars(select(Feedback).order_by(Feedback.created_at.desc())).all()]


@router.get("/admin/feedback", dependencies=[Depends(require_platform_admin)])
def all_feedback(db: Session = Depends(get_db)):
    with scoped(db, None):   # the app owner sees feedback from every business
        rows = db.execute(select(Feedback, Workspace.name, User.username)
                          .join(Workspace, Workspace.id == Feedback.workspace_id)
                          .outerjoin(User, User.id == Feedback.user_id)
                          .order_by((Feedback.status == "done"), Feedback.created_at.desc())).all()
        open_count = db.scalar(select(func.count(Feedback.id)).where(Feedback.status != "done")) or 0
    return {"open": open_count,
            "items": [_out(f, {"workspace": ws, "user": u}) for f, ws, u in rows]}


class FeedbackUpdate(BaseModel):
    status: str = Field(pattern=r"^(new|planned|done)$")
    reply: str | None = Field(default=None, max_length=4000)


@router.put("/admin/feedback/{feedback_id}", dependencies=[Depends(require_platform_admin)])
def handle_feedback(feedback_id: int, body: FeedbackUpdate, db: Session = Depends(get_db)):
    with scoped(db, None):
        f = db.get(Feedback, feedback_id)
        if f is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Feedback niet gevonden.")
        f.status, f.reply = body.status, (body.reply or "").strip() or None
        f.handled_at = datetime.now(timezone.utc) if body.status != "new" else None
        db.commit()
        return _out(f)
