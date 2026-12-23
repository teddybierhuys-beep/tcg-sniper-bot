"""Public waiting list (no login): join, see your place in line, and the owner's overview."""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_platform_admin
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.schemas.auth import EMAIL
from app.database.session import get_db
from app.models import WaitlistEntry
from app.services import mail, privacy
from app.services import waitlist as svc

router = APIRouter(prefix="/api/waitlist", tags=["waitlist"])
log = logging.getLogger(__name__)

PAGES = {"nl": "wachtlijst", "en": "waitlist", "de": "warteliste"}
# The confirmation e-mail holds no promotion: until the address is confirmed we don't know whose it is
# (required in Germany, sensible everywhere).
MAIL = {
    "nl": ("Bevestig je plek op de LootTracker-wachtlijst",
           "Iemand heeft dit e-mailadres aangemeld voor de wachtlijst van LootTracker.\n\n"
           "Was jij dat? Bevestig dan je aanmelding:\n{confirm}\n\n"
           "Je persoonlijke pagina met je plek in de rij:\n{status}\n\n"
           "Was jij het niet, of wil je van de lijst af? Dan wissen we je gegevens via deze link:\n{remove}\n"),
    "en": ("Confirm your place on the LootTracker waitlist",
           "Someone signed this e-mail address up for the LootTracker waitlist.\n\n"
           "Was it you? Please confirm:\n{confirm}\n\n"
           "Your personal page with your place in line:\n{status}\n\n"
           "Wasn't you, or want to leave the list? This link deletes your data:\n{remove}\n"),
    "de": ("Bestätige deinen Platz auf der LootTracker-Warteliste",
           "Jemand hat diese E-Mail-Adresse für die Warteliste von LootTracker angemeldet.\n\n"
           "Warst du das? Dann bestätige bitte deine Anmeldung:\n{confirm}\n\n"
           "Deine persönliche Seite mit deinem Platz in der Reihe:\n{status}\n\n"
           "Warst du es nicht oder möchtest du von der Liste? Über diesen Link löschen wir deine Daten:\n{remove}\n"),
}
LEAVE_MAIL = {
    "nl": ("Afmelden voor de LootTracker-wachtlijst",
           "Via deze link haal je jezelf van de wachtlijst en wissen we je gegevens:\n{remove}\n\n"
           "Heb je dit niet aangevraagd? Dan kun je deze e-mail negeren.\n"),
    "en": ("Leave the LootTracker waitlist",
           "This link takes you off the waitlist and deletes your data:\n{remove}\n\n"
           "Didn't ask for this? You can ignore this e-mail.\n"),
    "de": ("Von der LootTracker-Warteliste abmelden",
           "Über diesen Link nimmst du dich von der Warteliste und wir löschen deine Daten:\n{remove}\n\n"
           "Nicht angefordert? Dann kannst du diese E-Mail ignorieren.\n"),
}


class JoinIn(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL)
    language: str = Field(default="nl", pattern=r"^(nl|en|de)$")
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    platforms: list[str] = Field(default_factory=list, max_length=10)
    monthly_sales: str | None = Field(default=None, pattern=r"^(lt500|500-2000|2000-10000|gt10000)$")
    ref: str | None = Field(default=None, max_length=16)
    consent: bool


class TokenIn(BaseModel):
    token: str = Field(max_length=100)


class LeaveIn(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL)


def _base(language: str) -> str:
    return f"{get_settings().frontend_origin.rstrip('/')}/{PAGES.get(language, 'wachtlijst')}"


def _secret_link(entry: WaitlistEntry, purpose: str) -> str:
    """Behind the # so the secret never reaches a server log."""
    return f"{_base(entry.language)}#{purpose}={svc.link_token(entry, purpose)}"


def _links(code: str, language: str) -> dict:
    base = _base(language)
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
        sent = mail.send(entry.email, subject, text.format(
            status=links["status_url"], confirm=_secret_link(entry, "confirm"), remove=_secret_link(entry, "remove")))
    if not created:
        # Already on the list: do not show someone else's place to whoever typed the address;
        # the personal link goes to the address itself.
        return {"already": True, "email_sent": sent}
    log.info("Waitlist: new entry %s (%s)", entry.id, "referral" if entry.referred_by_id else "direct")
    return {"already": False, "email_sent": sent, "remove_token": svc.link_token(entry, "remove"),
            **svc.status(db, entry), **links}


@router.post("/confirm")
@limiter.limit("20/minute")
def confirm(request: Request, body: TokenIn, db: Session = Depends(get_db)):
    """The person clicked the link in their e-mail: the address is theirs."""
    entry = svc.by_token(db, body.token, "confirm")
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    if entry.confirmed_at is None:
        entry.confirmed_at = datetime.now(timezone.utc)
        db.commit()
    return {**svc.status(db, entry), **_links(entry.code, entry.language)}


@router.post("/leave")
@limiter.limit("20/minute")
def leave(request: Request, body: TokenIn, db: Session = Depends(get_db)):
    """Off the list: the entry is deleted. An old link (already deleted) is fine too."""
    entry = svc.by_token(db, body.token, "remove")
    if entry:
        privacy.remove_waitlist_entries(db, WaitlistEntry.id == entry.id)
        db.commit()
        log.info("Waitlist: an entry was removed on request")
    return {"ok": True}


@router.post("/leave-link")
@limiter.limit("3/minute;10/hour")
def leave_link(request: Request, body: LeaveIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Lost the e-mail with the link? Send a new one. The answer never tells whether an address is on the list."""
    if mail.configured() and (entry := svc.by_email(db, body.email)):
        subject, text = LEAVE_MAIL[entry.language]
        background.add_task(mail.send, entry.email, subject, text.format(remove=_secret_link(entry, "remove")))
    return {"email_enabled": mail.configured(), "contact": get_settings().support_email or None}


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


@router.delete("/admin/{entry_id}", status_code=204, dependencies=[Depends(require_platform_admin)])
def admin_remove(entry_id: int, db: Session = Depends(get_db)):
    """Someone asked by e-mail to be removed."""
    if not privacy.remove_waitlist_entries(db, WaitlistEntry.id == entry_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Deze aanmelding bestaat niet (meer).")
    db.commit()
