"""Account lock after too many wrong attempts, and two-step verification (an authenticator code
after the password).

Nobody can lock themselves out for good:
- every account gets 10 one-time recovery codes when two-step verification is switched on;
- the owner of a business can switch it off for a team member (Team & logins);
- the app owner can always use OWNER_RESET_CODE in the hosting dashboard, which also switches it off.
"""
import json
from datetime import datetime, timedelta, timezone

from cryptography.fernet import InvalidToken
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core import totp
from app.core.config import get_settings
from app.core.security import decrypt_secret, encrypt_secret, fernet_for
from app.models import User

TICKET_SECONDS = 300   # time between the password step and entering the code


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# --- Account lock ---------------------------------------------------------------------------

def ensure_not_locked(user: User) -> None:
    if user.locked_until and _aware(user.locked_until) > datetime.now(timezone.utc):
        minutes = max(1, round((_aware(user.locked_until) - datetime.now(timezone.utc)).total_seconds() / 60))
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Te veel foute pogingen. Dit account staat even op slot; probeer het over "
                            f"{minutes} minuten opnieuw.")


def register_failure(db: Session, user: User) -> None:
    cfg = get_settings()
    user.failed_logins = (user.failed_logins or 0) + 1
    if user.failed_logins >= cfg.login_max_failures:
        user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=cfg.login_lock_minutes)
        user.failed_logins = 0
    db.commit()


def clear_failures(user: User) -> None:
    user.failed_logins = 0
    user.locked_until = None


# --- Ticket between the password step and the code step -------------------------------------

def make_ticket(user: User) -> str:
    return fernet_for("two-step-ticket").encrypt(f"{user.id}:{user.password_hash[-16:]}".encode()).decode()


def read_ticket(db: Session, ticket: str) -> User:
    expired = HTTPException(status.HTTP_401_UNAUTHORIZED, "Dit duurde te lang. Log opnieuw in.")
    try:
        raw = fernet_for("two-step-ticket").decrypt(ticket.encode(), ttl=TICKET_SECONDS).decode()
    except (InvalidToken, ValueError):
        raise expired
    user_id, fingerprint = raw.split(":", 1)
    user = db.get(User, int(user_id))
    if user is None or user.password_hash[-16:] != fingerprint or not user.totp_enabled:
        raise expired
    return user


# --- Codes ----------------------------------------------------------------------------------

def _recovery_hashes(user: User) -> list[str]:
    try:
        return list(json.loads(user.recovery_codes or "[]"))
    except ValueError:
        return []


def recovery_codes_left(user: User) -> int:
    return len(_recovery_hashes(user))


def new_recovery_codes(user: User) -> list[str]:
    codes = totp.new_recovery_codes()
    user.recovery_codes = json.dumps([totp.hash_recovery_code(c) for c in codes])
    return codes


def check_code(user: User, code: str) -> bool:
    """An authenticator code (each works once) or an unused recovery code (used up afterwards)."""
    secret = decrypt_secret(user.totp_secret) if user.totp_secret else None
    if secret:
        step = totp.match(secret, code)
        if step is not None and (user.totp_last_step is None or step > user.totp_last_step):
            user.totp_last_step = step
            return True
    hashes = _recovery_hashes(user)
    h = totp.hash_recovery_code(code)
    if len(totp.normalise_recovery_code(code)) == 12 and h in hashes:
        hashes.remove(h)
        user.recovery_codes = json.dumps(hashes)
        return True
    return False


def start_setup(user: User) -> str:
    """A new (not yet active) key; becomes active after the first correct code."""
    secret = totp.new_secret()
    user.totp_secret = encrypt_secret(secret)
    user.totp_enabled = False
    user.totp_last_step = None
    return secret


def switch_off(user: User) -> None:
    user.totp_secret = None
    user.totp_enabled = False
    user.totp_last_step = None
    user.recovery_codes = None
