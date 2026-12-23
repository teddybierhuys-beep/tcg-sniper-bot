from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_token
from app.database.session import get_db
from app.database.tenancy import set_workspace
from app.models import User, UserSession

# Pages that keep working when a workspace's trial or subscription has ended, so the owner can
# still log in, pay, export or see their account.
ALWAYS_ALLOWED = ("/api/auth", "/api/billing", "/api/me", "/api/account", "/api/feedback")

# Pages that work before someone agreed to the (new) terms: log in, agree, cancel, export or delete.
WITHOUT_TERMS = ("/api/auth", "/api/billing", "/api/account")


def _as_aware(dt: datetime) -> datetime:
    # SQLite returns naive datetimes; we always store UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def user_from_cookie(request: Request, db: Session) -> User:
    """The logged-in person (401 when not logged in). Also limits this request's database session
    to their workspace, so every query only sees that business's data."""
    token = request.cookies.get(get_settings().session_cookie_name)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Je bent niet ingelogd.")
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None or _as_aware(session.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Je bent uitgelogd omdat je een tijd niet actief was. Log opnieuw in.")
    user = session.user
    set_workspace(db, user.workspace_id)
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """The logged-in person, who agreed to the terms (428 otherwise) and whose workspace still has
    access (trial or paid; 402 otherwise)."""
    user = user_from_cookie(request, db)
    from app.services import terms
    from app.services.billing import has_access
    if not request.url.path.startswith(WITHOUT_TERMS) and terms.must_accept(db, user):
        raise HTTPException(status.HTTP_428_PRECONDITION_REQUIRED,
                            "Ga eerst akkoord met de gebruiksvoorwaarden. Vernieuw de pagina om ze te lezen.")
    if not request.url.path.startswith(ALWAYS_ALLOWED) and not has_access(user.workspace):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                            "Je proefperiode of abonnement is afgelopen. Kies een abonnement om verder te gaan.")
    return user


def require_platform_admin(user: User = Depends(get_current_user)) -> User:
    """Changes to what all businesses share (shops, the catalogue, demo data) and the customer
    overview are only for people in the app owner's own workspace."""
    if not user.workspace.is_platform:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Dit wordt beheerd door de beheerder van de app. Neem contact op als er iets mist.")
    return user
