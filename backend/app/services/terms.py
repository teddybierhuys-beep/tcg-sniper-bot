"""The terms people must agree to, and the record of who agreed to what.

Changing a text in app/legal/ in a way that matters to customers? Raise TERMS_VERSION too: everyone
is then asked to agree again the next time they open the app."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import TermsAcceptance, User

TERMS_VERSION = "2026-12-22.3"
DOCS = ("voorwaarden", "privacy", "verwerkersovereenkomst")
# Privacy statement of the waiting list for people who don't read Dutch. Nobody has to agree to these.
WAITLIST_DOCS = {"wachtlijst-en": "en", "wachtlijst-de": "de"}
FOLLOWS = {
    "en": {"NAAM": "company name", "KVK": "KvK number", "ADRES": "address", "EMAIL": "e-mail address", "": "to follow"},
    "de": {"NAAM": "Firmenname", "KVK": "KvK-Nummer", "ADRES": "Adresse", "EMAIL": "E-Mail-Adresse", "": "folgt"},
}
FOLDER = Path(__file__).resolve().parents[1] / "legal"


def _details() -> dict[str, tuple[str, str]]:
    cfg = get_settings()
    return {"NAAM": (cfg.legal_name, "bedrijfsnaam"), "KVK": (cfg.legal_kvk, "KvK-nummer"),
            "ADRES": (cfg.legal_address, "adres"), "EMAIL": (cfg.support_email, "e-mailadres"),
            "PLAATS": (cfg.legal_city, "plaats")}


def missing_details() -> list[str]:
    """Business details that still have to be filled in (LEGAL_* and SUPPORT_EMAIL settings)."""
    return [label for value, label in _details().values() if not value.strip()]


def text(name: str) -> str:
    """One legal text with the business details filled in."""
    md = (FOLDER / f"{name}.md").read_text(encoding="utf-8")
    words = FOLLOWS.get(WAITLIST_DOCS.get(name, "nl"), {})
    for key, (value, label) in _details().items():
        md = md.replace("{{" + key + "}}", value.strip() or f"[{words.get(key, label)} {words.get('', 'volgt')}]")
    return f"{md.rstrip()}\n\n{'Version' if words else 'Versie'}: {TERMS_VERSION}\n"


def fingerprint() -> str:
    """Hash of the exact texts shown right now, stored with every agreement."""
    return hashlib.sha256("\n".join(text(name) for name in DOCS).encode("utf-8")).hexdigest()


def must_accept(db: Session, user: User) -> bool:
    """Everyone agrees once per version, except the app owner: those are their own terms."""
    if user.is_owner and user.workspace.is_platform:
        return False
    return db.scalar(select(TermsAcceptance.id).where(TermsAcceptance.user_id == user.id,
                                                      TermsAcceptance.version == TERMS_VERSION)) is None


def record(db: Session, user: User, *, business_use: bool) -> None:
    """Add the agreement (the caller commits)."""
    now = datetime.now(timezone.utc)
    db.add(TermsAcceptance(user_id=user.id, workspace_id=user.workspace_id, version=TERMS_VERSION,
                           text_sha256=fingerprint(), business_use=business_use, accepted_at=now))
    if user.is_owner:
        user.workspace.terms_accepted_at = now
