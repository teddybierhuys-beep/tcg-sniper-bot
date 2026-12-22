import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import _as_aware, get_current_user, user_from_cookie
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core import totp
from app.core.security import hash_password, hash_token, new_session_token, verify_nobody, verify_password
from app.database.session import get_db
from app.database.tenancy import scoped
from app.models import LoginLink, User, UserSession, Workspace
from app.schemas.auth import (
    AcceptTermsRequest, AuthStatus, ChangePasswordRequest, CodeConfirm, Credentials, ForgotPasswordRequest,
    LoginRequest, OwnerResetRequest, PasswordAndCode, PasswordConfirm, SignupRequest, TwoStepLogin, UseLinkRequest,
)
from app.services import mail, plans, terms, two_step, waitlist
from app.services.billing import has_access
from app.services.platforms import ensure_platforms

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


def drop_access(db: Session, user: User) -> None:
    """After a new password: log out everywhere, and one-time password links that are still open stop working."""
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.execute(delete(LoginLink).where(LoginLink.user_id == user.id))


def _valid_link(db: Session, token: str) -> LoginLink:
    link = db.scalar(select(LoginLink).where(LoginLink.token_hash == hash_token(token)))
    if link is None or _as_aware(link.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "Deze link werkt niet (meer). Vraag de eigenaar om een nieuwe link.")
    return link


@router.get("/status", response_model=AuthStatus)
def auth_status(request: Request, db: Session = Depends(get_db)) -> AuthStatus:
    setup_required = db.scalar(select(func.count(User.id))) == 0
    signup = get_settings().signup_enabled and not setup_required
    try:
        user = user_from_cookie(request, db)
    except HTTPException:
        return AuthStatus(setup_required=setup_required, authenticated=False, signup_enabled=signup)
    return AuthStatus(setup_required=setup_required, authenticated=True, username=user.username,
                      is_owner=user.is_owner, simple_mode=user.simple_mode, workspace_name=user.workspace.name,
                      is_platform_admin=user.workspace.is_platform, has_access=has_access(user.workspace),
                      signup_enabled=signup, two_step_enabled=user.totp_enabled, needs_terms=terms.must_accept(db, user),
                      terms_version=terms.TERMS_VERSION, support_email=get_settings().support_email.strip() or None)


@router.post("/accept-terms")
@limiter.limit("10/minute")
def accept_terms(request: Request, body: AcceptTermsRequest, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict:
    """Someone with a login agrees to the current terms (team members, and everyone after a change)."""
    if not body.accept:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Vink aan dat je akkoord gaat om verder te gaan.")
    if body.version != terms.TERMS_VERSION:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "De voorwaarden zijn net aangepast. Vernieuw de pagina en lees de nieuwe versie.")
    if terms.must_accept(db, user):
        terms.record(db, user, business_use=user.is_owner)
        try:
            db.commit()
        except IntegrityError:   # double click: the other request already saved it
            db.rollback()
    return {"ok": True}


def trial_days_for_new(db: Session) -> int:
    """Launch offer: the first launch_offer_count businesses get launch_offer_days free."""
    cfg = get_settings()
    customers = db.scalar(select(func.count(Workspace.id)).where(Workspace.is_platform.is_(False))) or 0
    return max(cfg.launch_offer_days, cfg.trial_days) if customers < cfg.launch_offer_count else cfg.trial_days


@router.get("/offer")
def launch_offer(db: Session = Depends(get_db)) -> dict:
    """For the sign-up page: how long the free period is right now, and how many offer places are left."""
    cfg = get_settings()
    customers = db.scalar(select(func.count(Workspace.id)).where(Workspace.is_platform.is_(False))) or 0
    return {"trial_days": trial_days_for_new(db), "offer_places_left": max(cfg.launch_offer_count - customers, 0),
            "offer_days": cfg.launch_offer_days, "founder_discount_pct": cfg.founder_discount_pct}


def _new_workspace(db: Session, name: str, *, platform: bool = False) -> Workspace:
    now = datetime.now(timezone.utc)
    customers = db.scalar(select(func.count(Workspace.id)).where(Workspace.is_platform.is_(False))) or 0
    founder, discount = (False, 0) if platform else plans.founder_terms(customers)
    ws = Workspace(name=name, is_platform=platform, plan="free" if platform else "trial", founder=founder,
                   discount_pct=discount,
                   trial_ends_at=None if platform else now + timedelta(days=trial_days_for_new(db)))
    db.add(ws)
    db.flush()
    with scoped(db, ws.id):
        ensure_platforms(db)
    return ws


@router.post("/setup", status_code=201)
@limiter.limit("5/minute")
def setup(request: Request, body: Credentials, response: Response, db: Session = Depends(get_db)) -> dict:
    """Create the very first (owner) account: the app owner's own business. Only possible while no
    account exists. More logins are added by the owner on the Team page."""
    if db.scalar(select(func.count(User.id))) > 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account already exists")
    ws = db.scalar(select(Workspace).where(Workspace.is_platform.is_(True)).order_by(Workspace.id)) \
        or _new_workspace(db, "Mijn bedrijf", platform=True)
    user = User(username=body.username, password_hash=hash_password(body.password), is_owner=True, workspace_id=ws.id)
    db.add(user)
    db.commit()
    log.info("Account created for %s", user.username)
    _start_session(db, user, response)
    return {"username": user.username}


@router.post("/signup", status_code=201)
@limiter.limit("3/minute")
def signup(request: Request, body: SignupRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """A new business creates its own account (own, separate workspace) and starts a free trial."""
    if not get_settings().signup_enabled or db.scalar(select(func.count(User.id))) == 0:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Aanmelden is op dit moment niet mogelijk.")
    if not body.accept_terms:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Ga akkoord met de voorwaarden en de privacyverklaring om verder te gaan.")
    if not body.business_use:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "LootTracker is alleen voor ondernemers. Bevestig dat je de app voor je bedrijf gebruikt.")
    email = body.email.strip().lower()
    if db.scalar(select(User.id).where(or_(func.lower(User.email) == email, func.lower(User.username) == email))):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Er bestaat al een account met dit e-mailadres. Log in of gebruik 'Wachtwoord vergeten'.")
    username = email if len(email) <= 64 else f"{email.split('@')[0][:50]}-{secrets.token_hex(3)}"
    ws = _new_workspace(db, body.business_name.strip())
    user = User(username=username, email=email, password_hash=hash_password(body.password), is_owner=True,
                simple_mode=True, workspace_id=ws.id)
    db.add(user)
    db.flush()
    terms.record(db, user, business_use=True)
    waitlist.apply_rewards(db, ws, email)   # free months earned by bringing in others on the waiting list
    db.commit()
    log.info("New business signed up (workspace %s)", ws.id)
    _start_session(db, user, response)
    return {"username": user.username, "workspace": ws.name}


@router.post("/forgot")
@limiter.limit("3/minute;10/hour")
def forgot_password(request: Request, body: ForgotPasswordRequest, background: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    """E-mail a one-time link to choose a new password. Always gives the same answer, so nobody can
    find out which e-mail addresses have an account."""
    answer = {"ok": True, "email_enabled": mail.configured()}
    if not mail.configured():
        return answer
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.strip().lower()))
    if user is None:
        return answer
    token, expires = create_login_link(db, user)
    link = f"{get_settings().frontend_origin.rstrip('/')}/welkom#{token}"
    # Sent after the answer: waiting for the mail service would show that this address has an account.
    background.add_task(
        mail.send, user.email, "Nieuw wachtwoord kiezen",
        f"Hallo,\n\nVia deze link kies je een nieuw wachtwoord (geldig tot {expires:%d-%m-%Y %H:%M} UTC):\n"
        f"{link}\n\nHeb je dit niet aangevraagd? Dan kun je deze e-mail negeren.\n")
    return answer


def _finish_login(db: Session, user: User, response: Response) -> dict:
    """After a correct password: ask for the authenticator code when two-step verification is on."""
    if user.totp_enabled:
        db.commit()
        return {"username": user.username, "two_step_required": True, "ticket": two_step.make_ticket(user)}
    two_step.clear_failures(user)
    _start_session(db, user, response)
    return {"username": user.username}


@router.post("/login")
@limiter.limit(get_settings().login_rate_limit)
def login(request: Request, body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    name = body.username.strip().lower()
    user = db.scalar(select(User).where(or_(func.lower(User.username) == name, func.lower(User.email) == name)))
    if user is not None:
        two_step.ensure_not_locked(user)
    if user is None or user.password_hash == NO_PASSWORD:
        verify_nobody(body.password)
    if user is None or not verify_password(body.password, user.password_hash):
        log.warning("Failed login attempt")
        if user is not None:
            two_step.register_failure(db, user)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    return _finish_login(db, user, response)


@router.post("/login/two-step")
@limiter.limit(get_settings().login_rate_limit)
def login_two_step(request: Request, body: TwoStepLogin, response: Response, db: Session = Depends(get_db)) -> dict:
    """Second step of logging in: the code from the authenticator app (or a recovery code)."""
    user = two_step.read_ticket(db, body.ticket)
    two_step.ensure_not_locked(user)
    if not two_step.check_code(user, body.code):
        log.warning("Wrong two-step code")
        two_step.register_failure(db, user)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Die code klopt niet. Kijk of de tijd op je telefoon goed staat.")
    two_step.clear_failures(user)
    _start_session(db, user, response)
    return {"username": user.username, "recovery_codes_left": two_step.recovery_codes_left(user)}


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
    drop_access(db, user)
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
    drop_access(db, user)   # also uses up the link
    db.commit()
    log.info("Password chosen via one-time link for %s", user.username)
    return _finish_login(db, user, response)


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
    owner = db.scalar(select(User).join(Workspace, Workspace.id == User.workspace_id)
                      .where(User.is_owner.is_(True), Workspace.is_platform.is_(True)).order_by(User.id))
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Er is nog geen eigenaarsaccount.")
    owner.password_hash = hash_password(body.new_password)
    two_step.switch_off(owner)       # lost phone and recovery codes: this is the way back in
    two_step.clear_failures(owner)
    drop_access(db, owner)
    db.commit()
    log.info("Owner password reset with OWNER_RESET_CODE")
    _start_session(db, owner, response)
    return {"username": owner.username}


@router.get("/owner-reset")
def owner_reset_available() -> dict:
    return {"enabled": len(get_settings().owner_reset_code) >= 16}


# --- Two-step verification (Instellingen) ---------------------------------------------------

def _check_password(user: User, password: str) -> None:
    if not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Je wachtwoord klopt niet.")


@router.get("/two-step")
def two_step_status(user: User = Depends(get_current_user)) -> dict:
    return {"enabled": user.totp_enabled, "recovery_codes_left": two_step.recovery_codes_left(user)}


@router.post("/two-step/setup")
@limiter.limit("5/minute")
def two_step_setup(request: Request, body: PasswordConfirm, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict:
    """Step 1: a new key for the authenticator app (shown as a QR code). Not active yet."""
    if user.totp_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tweestapsverificatie staat al aan.")
    _check_password(user, body.password)
    secret = two_step.start_setup(user)
    db.commit()
    return {"secret": secret, "uri": totp.provisioning_uri(secret, user.email or user.username)}


@router.post("/two-step/enable")
@limiter.limit("10/minute")
def two_step_enable(request: Request, body: CodeConfirm, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict:
    """Step 2: the first code from the app proves it works. Returns the recovery codes (shown once)."""
    if user.totp_enabled or not user.totp_secret:
        raise HTTPException(status.HTTP_409_CONFLICT, "Begin opnieuw met 'Tweestapsverificatie aanzetten'.")
    if not two_step.check_code(user, body.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Die code klopt niet. Kijk of de tijd op je telefoon goed staat.")
    user.totp_enabled = True
    codes = two_step.new_recovery_codes(user)
    db.commit()
    log.info("Two-step verification switched on for %s", user.username)
    return {"enabled": True, "recovery_codes": codes}


@router.post("/two-step/disable")
@limiter.limit("5/minute")
def two_step_disable(request: Request, body: PasswordAndCode, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> dict:
    if not user.totp_enabled:
        return {"enabled": False}
    _check_password(user, body.password)
    if not two_step.check_code(user, body.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Die code klopt niet.")
    two_step.switch_off(user)
    db.commit()
    log.info("Two-step verification switched off for %s", user.username)
    return {"enabled": False}


@router.post("/two-step/recovery-codes")
@limiter.limit("5/minute")
def two_step_new_codes(request: Request, body: PasswordAndCode, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> dict:
    """Ten fresh recovery codes; the old ones stop working."""
    if not user.totp_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tweestapsverificatie staat uit.")
    _check_password(user, body.password)
    if not two_step.check_code(user, body.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Die code klopt niet.")
    codes = two_step.new_recovery_codes(user)
    db.commit()
    return {"recovery_codes": codes}
