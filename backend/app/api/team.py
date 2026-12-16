"""Accounts. Everyone shares the same business data; the owner (first account) manages logins.
Each person has their own simple-mode choice and their own Telegram chat for alerts."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.core.security import hash_password
from app.database.session import get_db
from app.models import User, UserSession
from app.schemas.auth import Credentials
from app.services import telegram

router = APIRouter(prefix="/api", tags=["team"])

MAX_USERS = 5
CHAT_ID = r"^-?\d{1,20}$|^@[A-Za-z0-9_]{5,32}$"


def require_owner(user: User = Depends(get_current_user)) -> User:
    if not user.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner account can manage logins.")
    return user


def _out(u: User, me: User | None = None) -> dict:
    return {"id": u.id, "username": u.username, "is_owner": u.is_owner, "simple_mode": u.simple_mode,
            "telegram_chat_id": u.telegram_chat_id, "is_me": me is not None and u.id == me.id}


class NewUser(Credentials):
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
    if db.scalar(select(func.count(User.id))) >= MAX_USERS:
        raise HTTPException(status.HTTP_409_CONFLICT, f"At most {MAX_USERS} accounts.")
    if db.scalar(select(User.id).where(func.lower(User.username) == body.username.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is already taken.")
    u = User(username=body.username, password_hash=hash_password(body.password), simple_mode=body.simple_mode)
    db.add(u)
    db.commit()
    return _out(u, owner)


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
