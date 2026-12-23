"""The waiting list before launch: sign up, a personal referral link, a place in line, rewards.

- Place in line: earlier sign-ups come first; every person someone brings in moves them
  `referral_position_boost` places up.
- Reward: every `referral_bonus_every` people someone brings in = `referral_bonus_days` extra free
  days, up to `referral_bonus_max_days`. It is added to the free period when that person creates
  their business account with the same e-mail address (see apply_rewards, called from sign-up).
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import WaitlistEntry, Workspace

PLATFORMS = ("whatnot", "ebay", "cardmarket", "tcgplayer", "vinted", "marktplaats", "own_shop", "other")
SALES_BUCKETS = ("lt500", "500-2000", "2000-10000", "gt10000")
LANGUAGES = ("nl", "en", "de")
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O or 1/I: easy to read out loud


def new_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if not db.scalar(select(WaitlistEntry.id).where(WaitlistEntry.code == code)):
            return code


def by_code(db: Session, code: str | None) -> WaitlistEntry | None:
    if not code:
        return None
    return db.scalar(select(WaitlistEntry).where(WaitlistEntry.code == code.strip().upper()))


def link_token(entry: WaitlistEntry, purpose: str) -> str:
    """Secret for the "confirm" or "remove" link in this person's e-mails. Signed with SECRET_KEY, so
    nothing extra is stored; the public referral code can't be used for it. Stops working once the
    entry is gone, also when the address signs up again later."""
    return f"{entry.id}.{_signature(entry, purpose)}"


def _signature(entry: WaitlistEntry, purpose: str) -> str:
    text = f"waitlist:{purpose}:{entry.id}:{entry.code}:{entry.email}"
    return hmac.new(get_settings().secret_key.encode("utf-8"), text.encode("utf-8"), hashlib.sha256).hexdigest()


def by_token(db: Session, token: str, purpose: str) -> WaitlistEntry | None:
    entry_id, _, signature = token.partition(".")
    if not (entry_id.isascii() and entry_id.isdigit() and len(entry_id) < 10 and signature.isascii()):
        return None
    entry = db.get(WaitlistEntry, int(entry_id))
    return entry if entry and hmac.compare_digest(signature, _signature(entry, purpose)) else None


def by_email(db: Session, email: str) -> WaitlistEntry | None:
    return db.scalar(select(WaitlistEntry).where(WaitlistEntry.email == email.strip().lower()))


def referral_counts(db: Session) -> dict[int, int]:
    rows = db.execute(select(WaitlistEntry.referred_by_id, func.count())
                      .where(WaitlistEntry.referred_by_id.is_not(None)).group_by(WaitlistEntry.referred_by_id)).all()
    return dict(rows)


def positions(db: Session) -> dict[int, int]:
    """Entry id -> place in line (1 = first)."""
    boost = get_settings().referral_position_boost
    refs = referral_counts(db)
    ids = list(db.scalars(select(WaitlistEntry.id).order_by(WaitlistEntry.created_at, WaitlistEntry.id)))
    ranked = sorted(enumerate(ids), key=lambda t: (t[0] - boost * refs.get(t[1], 0), t[0]))
    return {entry_id: place for place, (_, entry_id) in enumerate(ranked, start=1)}


def bonus_days(referrals: int) -> int:
    cfg = get_settings()
    if cfg.referral_bonus_every <= 0:
        return 0
    return min((referrals // cfg.referral_bonus_every) * cfg.referral_bonus_days, cfg.referral_bonus_max_days)


def status(db: Session, entry: WaitlistEntry) -> dict:
    refs = referral_counts(db).get(entry.id, 0)
    cfg = get_settings()
    every = cfg.referral_bonus_every
    return {
        "code": entry.code, "position": positions(db).get(entry.id), "total": total(db), "referrals": refs,
        "bonus_days": bonus_days(refs), "max_bonus_days": cfg.referral_bonus_max_days,
        "next_bonus_in": (every - refs % every) if every > 0 and bonus_days(refs) < cfg.referral_bonus_max_days else None,
        "language": entry.language, "confirmed": entry.confirmed_at is not None,
    }


def total(db: Session) -> int:
    return db.scalar(select(func.count(WaitlistEntry.id))) or 0


def founder_places_left(db: Session) -> int:
    customers = db.scalar(select(func.count(Workspace.id)).where(Workspace.is_platform.is_(False))) or 0
    return max(get_settings().launch_offer_count - customers, 0)


def join(db: Session, *, email: str, language: str, country: str | None, platforms: list[str],
         monthly_sales: str | None, ref: str | None) -> tuple[WaitlistEntry, bool]:
    """Add someone to the list. Returns (entry, created); an address already on the list is not added twice."""
    email = email.strip().lower()
    existing = by_email(db, email)
    if existing:
        return existing, False
    referrer = by_code(db, ref)
    entry = WaitlistEntry(
        email=email, code=new_code(db), referred_by_id=referrer.id if referrer else None, language=language,
        country=country, platforms=",".join(p for p in PLATFORMS if p in set(platforms)) or None,
        monthly_sales=monthly_sales, consent_at=datetime.now(timezone.utc))
    db.add(entry)
    db.flush()
    return entry, True


def apply_rewards(db: Session, ws: Workspace, email: str) -> int:
    """Called when a business account is created: link it to its waiting-list entry (same e-mail)
    and add the earned free days to the trial. Returns the number of days added."""
    entry = by_email(db, email)
    if entry is None or entry.converted_workspace_id is not None:
        return 0
    entry.converted_workspace_id = ws.id
    days = bonus_days(referral_counts(db).get(entry.id, 0))
    if days and ws.trial_ends_at:
        ws.trial_ends_at = ws.trial_ends_at + timedelta(days=days)
        entry.bonus_days_granted = days
    return days


def overview(db: Session) -> dict:
    """For the app owner: how big the list is and who it is."""
    entries = list(db.scalars(select(WaitlistEntry).order_by(WaitlistEntry.created_at.desc())))
    refs = referral_counts(db)
    pos = positions(db)
    by_country: dict[str, int] = {}
    by_platform: dict[str, int] = {}
    by_sales: dict[str, int] = {}
    for e in entries:
        by_country[e.country or "?"] = by_country.get(e.country or "?", 0) + 1
        by_sales[e.monthly_sales or "?"] = by_sales.get(e.monthly_sales or "?", 0) + 1
        for p in (e.platforms or "").split(","):
            if p:
                by_platform[p] = by_platform.get(p, 0) + 1
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)

    def aware(dt):
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return {
        "total": len(entries), "last_7_days": sum(1 for e in entries if aware(e.created_at) >= week_ago),
        "via_referral": sum(1 for e in entries if e.referred_by_id), "converted": sum(1 for e in entries if e.converted_workspace_id),
        "confirmed": sum(1 for e in entries if e.confirmed_at), "by_country": by_country, "by_platform": by_platform, "by_sales": by_sales,
        "founder_places_left": founder_places_left(db),
        "entries": [{"id": e.id, "email": e.email, "created_at": aware(e.created_at).isoformat(), "language": e.language,
                     "country": e.country, "platforms": (e.platforms or "").split(",") if e.platforms else [],
                     "monthly_sales": e.monthly_sales, "referrals": refs.get(e.id, 0), "position": pos.get(e.id),
                     "confirmed": e.confirmed_at is not None,
                     "converted": e.converted_workspace_id is not None} for e in entries[:500]],
    }
