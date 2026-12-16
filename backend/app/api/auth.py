import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.database.session import get_db
from app.models import User, UserSession
from app.schemas.auth import AuthStatus, ChangePasswordRequest, Credentials, LoginRequest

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
    user = db.scalar(select(User).where(User.username == body.username))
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
