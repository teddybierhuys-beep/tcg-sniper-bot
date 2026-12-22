from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.models import Notification, User
from app.services import analyst, billing, telegram
from app.services.bootstrap import get_or_create_settings
from app.services.intelligence import restock_overview, saturation_overview

router = APIRouter(prefix="/api", tags=["intelligence"], dependencies=[Depends(get_current_user)])


def _iso(dt):
    from datetime import timezone
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


# ---------- Telegram ----------
class TelegramIn(BaseModel):
    enabled: bool
    chat_id: str | None = Field(default=None, pattern=r"^-?\d{1,20}$|^@[A-Za-z0-9_]{5,32}$")
    categories: list[str] | None = None


def _telegram_out(db: Session) -> dict:
    s = get_or_create_settings(db)
    unsent = db.scalar(select(func.count(Notification.id)).where(Notification.sent_at.is_(None), Notification.is_demo.is_(False)))
    return {"bot_configured": telegram.configured(), "enabled": s.telegram_enabled, "chat_id": s.telegram_chat_id,
            "categories": s.telegram_categories if s.telegram_categories is not None else list(telegram.CATEGORIES),
            "all_categories": telegram.CATEGORIES, "last_sent_at": _iso(s.telegram_last_sent_at),
            "last_error": s.telegram_last_error, "unsent_real_alerts": unsent, "max_age_hours": telegram.MAX_AGE_HOURS}


@router.get("/telegram")
def get_telegram(db: Session = Depends(get_db)):
    return _telegram_out(db)


@router.put("/telegram")
def update_telegram(body: TelegramIn, db: Session = Depends(get_db)):
    if body.categories is not None and any(c not in telegram.CATEGORIES for c in body.categories):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Onbekend soort melding.")
    if body.enabled and not body.chat_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Vul eerst je chat-id in voordat je Telegram aanzet.")
    s = get_or_create_settings(db)
    s.telegram_enabled, s.telegram_chat_id, s.telegram_categories = body.enabled, body.chat_id, body.categories
    db.commit()
    return _telegram_out(db)


@router.post("/telegram/test")
@limiter.limit("5/minute")
def test_telegram(request: Request, db: Session = Depends(get_db)):
    s = get_or_create_settings(db)
    if not s.telegram_chat_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Vul eerst je chat-id in en sla hem op.")
    try:
        telegram.send_text(s.telegram_chat_id, "LootTracker: dit is een test. Telegram-meldingen werken.")
    except telegram.TelegramError as e:
        s.telegram_last_error = str(e)
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    s.telegram_last_error = None
    db.commit()
    return {"sent": True}


# ---------- Restock intelligence & saturation ----------
@router.get("/intel/restocks")
def restocks(db: Session = Depends(get_db)):
    return restock_overview(db)


@router.get("/intel/saturation")
def saturation(db: Session = Depends(get_db)):
    return saturation_overview(db)


# ---------- AI Analyst ----------
class QuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


@router.get("/analyst")
def analyst_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"configured": analyst.configured(), "model": get_settings().analyst_model, "brief": analyst.build_brief(db),
            "allowance": billing.ai_allowance(user.workspace)}


@router.post("/analyst/ask")
@limiter.limit("10/minute")
def analyst_ask(request: Request, body: QuestionIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if analyst.configured():
        try:
            billing.use_ai_question(user.workspace)   # monthly allowance per plan
        except billing.BillingError as e:
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, str(e)) from e
        db.commit()
    try:
        return analyst.ask(db, body.question)
    except analyst.AnalystError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
