import hmac
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import _as_aware, get_current_user
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.database.session import get_db
from app.models import LoginLink, User, UserSession
from app.schemas.auth import (
    AuthStatus, ChangePasswordRequest, Credentials, LoginRequest, OwnerResetRequest, UseLinkRequest,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger(__name__)


def _start_session(db: Session, user: User, response: Response) -> None:
    settings = get_settings()
    token = new_session_token()
    now = datetime.now(timezone.utc)
    db.execute(delete(UserSession).where(UserSession.expires_at < now))  # tidy expired sessions
    db.add(UserSession(user_id=user.id, token_hash=hash_token(token), created_at=now,
                       expires_at=now + timedelta(hours=settings.session_hours)))
    db.commit()
    response.set_cookie(
        settings.session_cookie_name, token, max_age=settings.session_hours * 3600,
        httponly=True, secure=settings.cookie_secure, samesite="lax", path="/",
    )


# Password hash for an account that has no password yet: bcrypt can never match it.
NO_PASSWORD = "!"


def create_login_link(db: Session, user: User) -> tuple[str, datetime]:
    """Make a fresh one-time link for this person (older links of theirs stop working).
    Returns the secret code, which goes in the link and is never stored."""
    token = new_session_token()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=get_settings().login_link_hours)
    db.execute(delete(LoginLink).where(LoginLink.user_id == user.id))
    db.add(LoginLink(user_id=user.id, token_hash=hash_token(token), created_at=now, expires_at=expires))
    db.commit()
    return token, expires


def _valid_link(db: Session, token: str) -> LoginLink:
    link = db.scalar(select(LoginLink).where(LoginLink.token_hash == hash_token(token)))
    if link is None or _as_aware(link.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "Deze link werkt niet (meer). Vraag de eigenaar om een nieuwe link.")
    return link


@router.get("/status", response_model=AuthStatus)
def auth_status(request: Request, db: Session = Depends(get_db)) -> AuthStatus:
    setup_required = db.scalar(select(func.count(User.id))) == 0
    try:
        user = get_current_user(request, db)
        return AuthStatus(setup_required=setup_required, authenticated=True, username=user.username,
                          is_owner=user.is_owner, simple_mode=user.simple_mode)
    except HTTPException:
        return AuthStatus(setup_required=setup_required, authenticated=False)


@router.post("/setup", status_code=201)
@limiter.limit("5/minute")
def setup(request: Request, body: Credentials, response: Response, db: Session = Depends(get_db)) -> dict:
    """Create the first (owner) account. Only possible while no account exists.
    More accounts are added by the owner on the Team page."""
    if db.scalar(select(func.count(User.id))) > 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account already exists")
    user = User(username=body.username, password_hash=hash_password(body.password), is_owner=True)
    db.add(user)
    db.commit()
    log.info("Account created for %s", user.username)
    _start_session(db, user, response)
    return {"username": user.username}


@router.post("/login")
@limiter.limit(get_settings().login_rate_limit)
def login(request: Request, body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    user = db.scalar(select(User).where(func.lower(User.username) == body.username.strip().lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        log.warning("Failed login attempt")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    _start_session(db, user, response)
    return {"username": user.username}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
        db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
    return {"ok": True}


@router.post("/change-password")
@limiter.limit("5/minute")
def change_password(request: Request, body: ChangePasswordRequest, response: Response,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")
    user.password_hash = hash_password(body.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))  # log out everywhere
    db.commit()
    _start_session(db, user, response)
    return {"ok": True}


@router.get("/link/{token}")
@limiter.limit("20/minute")
def check_link(request: Request, token: str, db: Session = Depends(get_db)) -> dict:
    """Who a one-time link is for, so the page can greet them by name."""
    link = _valid_link(db, token)
    user = db.get(User, link.user_id)
    return {"username": user.username, "new_account": user.password_hash == NO_PASSWORD}


@router.post("/link")
@limiter.limit("10/minute")
def use_link(request: Request, body: UseLinkRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """The person chooses their own password with a one-time link; nobody else ever sees it."""
    link = _valid_link(db, body.token)
    user = db.get(User, link.user_id)
    user.password_hash = hash_password(body.new_password)
    db.execute(delete(LoginLink).where(LoginLink.user_id == user.id))   # the link is used up
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))  # log out old sessions
    db.commit()
    log.info("Password chosen via one-time link for %s", user.username)
    _start_session(db, user, response)
    return {"username": user.username}


@router.post("/owner-reset")
@limiter.limit("5/minute")
def owner_reset(request: Request, body: OwnerResetRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """Forgotten owner password: only works while OWNER_RESET_CODE is set in the hosting dashboard."""
    code = get_settings().owner_reset_code
    if len(code) < 16:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Herstellen staat uit.")
    if not hmac.compare_digest(body.code.encode("utf-8"), code.encode("utf-8")):
        log.warning("Failed owner reset attempt")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Die herstelcode klopt niet.")
    owner = db.scalar(select(User).where(User.is_owner.is_(True)).order_by(User.id))
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Er is nog geen eigenaarsaccount.")
    owner.password_hash = hash_password(body.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == owner.id))
    db.commit()
    log.info("Owner password reset with OWNER_RESET_CODE")
    _start_session(db, owner, response)
    return {"username": owner.username}


@router.get("/owner-reset")
def owner_reset_available() -> dict:
    return {"enabled": len(get_settings().owner_reset_code) >= 16}
