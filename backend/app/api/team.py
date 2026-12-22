"""Accounts within one business. Everyone in a business shares its data; the owner manages logins.
Each person has their own simple-mode choice and their own Telegram chat for alerts."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.api.auth import NO_PASSWORD, create_login_link
from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.core.security import hash_password
from app.database.session import get_db
from app.database.tenancy import scoped
from app.models import User, UserSession
from app.services import plans, telegram, two_step

router = APIRouter(prefix="/api", tags=["team"])

CHAT_ID = r"^-?\d{1,20}$|^@[A-Za-z0-9_]{5,32}$"


def require_owner(user: User = Depends(get_current_user)) -> User:
    if not user.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner account can manage logins.")
    return user


def _out(u: User, me: User | None = None) -> dict:
    return {"id": u.id, "username": u.username, "is_owner": u.is_owner, "simple_mode": u.simple_mode,
            "telegram_chat_id": u.telegram_chat_id, "is_me": me is not None and u.id == me.id,
            "password_set": u.password_hash != NO_PASSWORD, "two_step_enabled": u.totp_enabled}


def _with_link(out: dict, token: str, expires) -> dict:
    return {**out, "link_code": token, "link_expires_at": expires.isoformat()}


class NewUser(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    # Leave empty (the normal way): the new person gets a one-time link and chooses their own password.
    password: str | None = Field(default=None, min_length=10, max_length=200)
    simple_mode: bool = True


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=10, max_length=200)


class MeUpdate(BaseModel):
    simple_mode: bool | None = None
    telegram_chat_id: str | None = Field(default=None, pattern=CHAT_ID)
    clear_telegram: bool = False


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return _out(user, user)


@router.put("/me")
def update_me(body: MeUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.simple_mode is not None:
        user.simple_mode = body.simple_mode
    if body.clear_telegram:
        user.telegram_chat_id = None
    elif body.telegram_chat_id:
        user.telegram_chat_id = body.telegram_chat_id
    db.commit()
    return _out(user, user)


@router.post("/me/telegram/test")
@limiter.limit("5/minute")
def test_my_telegram(request: Request, user: User = Depends(get_current_user)):
    if not user.telegram_chat_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Vul eerst je Telegram chat-id in.")
    try:
        telegram.send_text(user.telegram_chat_id, f"Testbericht voor {user.username}: Telegram-meldingen werken.")
    except telegram.TelegramError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    return {"ok": True}


@router.get("/team/users")
def list_users(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_out(u, user) for u in db.scalars(select(User).order_by(User.id)).all()]


@router.post("/team/users", status_code=201)
@limiter.limit("10/minute")
def add_user(request: Request, body: NewUser, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    plans.check_room(owner.workspace, "logins", db.scalar(select(func.count(User.id))) or 0)
    with scoped(db, None):   # usernames are unique across all businesses (they log in on the same page)
        taken = db.scalar(select(User.id).where(or_(func.lower(User.username) == body.username.lower(),
                                                    func.lower(User.email) == body.username.lower())))
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is already taken.")
    pw_hash = hash_password(body.password) if body.password else NO_PASSWORD
    u = User(username=body.username, password_hash=pw_hash, simple_mode=body.simple_mode)
    db.add(u)
    db.commit()
    if body.password:
        return _out(u, owner)
    return _with_link(_out(u, owner), *create_login_link(db, u))


@router.post("/team/users/{user_id}/link")
@limiter.limit("10/minute")
def new_login_link(request: Request, user_id: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """A fresh one-time link so this person can (re)choose their own password, e.g. when they forgot it."""
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    if u.id == owner.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Change your own password in Settings.")
    return _with_link(_out(u, owner), *create_login_link(db, u))


@router.put("/team/users/{user_id}/password")
@limiter.limit("10/minute")
def reset_password(request: Request, user_id: int, body: PasswordReset, owner: User = Depends(require_owner),
                   db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    if u.id == owner.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Change your own password in Settings.")
    u.password_hash = hash_password(body.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == u.id))  # log them out everywhere
    db.commit()
    return _out(u, owner)


@router.delete("/team/users/{user_id}/two-step")
@limiter.limit("10/minute")
def reset_two_step(request: Request, user_id: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """A team member lost their phone and recovery codes: the owner switches two-step verification off
    (and lifts a lock after wrong attempts). The person can switch it on again in Settings."""
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    if u.id == owner.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Change your own two-step verification in Settings.")
    two_step.switch_off(u)
    two_step.clear_failures(u)
    db.commit()
    return _out(u, owner)


@router.delete("/team/users/{user_id}", status_code=204)
def remove_user(user_id: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    if u.id == owner.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot remove your own account.")
    db.delete(u)
    db.commit()
    return Response(status_code=204)
