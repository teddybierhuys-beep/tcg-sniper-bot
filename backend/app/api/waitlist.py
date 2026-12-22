"""Public waiting list (no login): join, see your place in line, and the owner's overview."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_platform_admin
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.schemas.auth import EMAIL
from app.database.session import get_db
from app.services import mail
from app.services import waitlist as svc

router = APIRouter(prefix="/api/waitlist", tags=["waitlist"])
log = logging.getLogger(__name__)

PAGES = {"nl": "wachtlijst", "en": "waitlist", "de": "warteliste"}
MAIL = {
    "nl": ("Je staat op de LootTracker-wachtlijst",
           "Bedankt voor je aanmelding! Je persoonlijke pagina met je plek in de rij:\n{status}\n\n"
           "Deel deze link met andere verkopers. Iedereen die zich via jou aanmeldt, zet je hoger in de rij "
           "en levert je extra gratis maanden op:\n{share}\n\nJe kunt je altijd afmelden door op deze mail te antwoorden.\n"),
    "en": ("You're on the LootTracker waitlist",
           "Thanks for joining! Your personal page with your place in line:\n{status}\n\n"
           "Share this link with other sellers. Everyone who joins through you moves you up the list "
           "and earns you extra free months:\n{share}\n\nReply to this e-mail at any time to be removed.\n"),
    "de": ("Du stehst auf der LootTracker-Warteliste",
           "Danke für deine Anmeldung! Deine persönliche Seite mit deinem Platz in der Reihe:\n{status}\n\n"
           "Teile diesen Link mit anderen Verkäufern. Jede Anmeldung über dich bringt dich nach vorne "
           "und dir zusätzliche Gratismonate:\n{share}\n\nAntworte auf diese E-Mail, um dich jederzeit abzumelden.\n"),
}


class JoinIn(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL)
    language: str = Field(default="nl", pattern=r"^(nl|en|de)$")
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    platforms: list[str] = Field(default_factory=list, max_length=10)
    monthly_sales: str | None = Field(default=None, pattern=r"^(lt500|500-2000|2000-10000|gt10000)$")
    ref: str | None = Field(default=None, max_length=16)
    consent: bool


def _links(code: str, language: str) -> dict:
    base = f"{get_settings().frontend_origin.rstrip('/')}/{PAGES.get(language, 'wachtlijst')}"
    return {"status_url": f"{base}?code={code}", "share_url": f"{base}?ref={code}"}


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    cfg = get_settings()
    return {"total": svc.total(db), "founder_places": cfg.launch_offer_count,
            "founder_places_left": svc.founder_places_left(db), "founder_discount_pct": cfg.founder_discount_pct,
            "founder_free_days": cfg.launch_offer_days, "referral_bonus_every": cfg.referral_bonus_every,
            "referral_bonus_days": cfg.referral_bonus_days, "referral_bonus_max_days": cfg.referral_bonus_max_days}


@router.post("", status_code=201)
@limiter.limit("5/minute;20/hour")
def join(request: Request, body: JoinIn, db: Session = Depends(get_db)):
    if not body.consent:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "consent")
    entry, created = svc.join(db, email=body.email, language=body.language, country=body.country,
                              platforms=body.platforms, monthly_sales=body.monthly_sales, ref=body.ref)
    db.commit()
    links = _links(entry.code, entry.language)
    sent = False
    if mail.configured():
        subject, text = MAIL[entry.language]
        sent = mail.send(entry.email, subject, text.format(status=links["status_url"], share=links["share_url"]))
    if not created:
        # Already on the list: do not show someone else's place to whoever typed the address;
        # the personal link goes to the address itself.
        return {"already": True, "email_sent": sent}
    log.info("Waitlist: new entry %s (%s)", entry.id, "referral" if entry.referred_by_id else "direct")
    return {"already": False, "email_sent": sent, **svc.status(db, entry), **links}


@router.get("/me/{code}")
@limiter.limit("30/minute")
def me(request: Request, code: str, db: Session = Depends(get_db)):
    entry = svc.by_code(db, code)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    return {**svc.status(db, entry), **_links(entry.code, entry.language)}


@router.get("/admin", dependencies=[Depends(require_platform_admin)])
def admin_overview(db: Session = Depends(get_db)):
    return svc.overview(db)
