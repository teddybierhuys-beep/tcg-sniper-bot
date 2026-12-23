"""Subscription page, Mollie webhook, and the business's own account (export / delete)."""
import logging
import re
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import parse_qs

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import verify_password
from app.database.base import Base
from app.database.session import get_db
from app.database.tenancy import scoped
from app.models import LoginLink, ProductWatchlist, SharedOrOwn, TenantScoped, User, Workspace
from app.schemas.auth import EMAIL, login_name
from app.services import billing, mail, privacy, terms

router = APIRouter(prefix="/api", tags=["billing"])
log = logging.getLogger(__name__)


def _owner(user: User = Depends(get_current_user)) -> User:
    if not user.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Alleen de eigenaar van het account kan dit regelen.")
    return user


class CheckoutIn(BaseModel):
    plan: str = Field(pattern=r"^(basic|pro|max)$")
    currency: str = Field(default="EUR", pattern=r"^(EUR|GBP|USD)$")
    interval: str = Field(default="month", pattern=r"^(month|year)$")


@router.get("/billing")
def billing_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    usage = {"logins": db.scalar(select(func.count(User.id))) or 0,
             "watches": db.scalar(select(func.count(ProductWatchlist.id)).where(ProductWatchlist.is_active)) or 0}
    return {**billing.summary(user.workspace), "usage": usage, "workspace_name": user.workspace.name,
            "is_owner": user.is_owner}


@router.post("/billing/checkout")
@limiter.limit("5/minute")
def checkout(request: Request, body: CheckoutIn, user: User = Depends(_owner), db: Session = Depends(get_db)):
    if not billing.billing_enabled():
        raise HTTPException(status.HTTP_409_CONFLICT, "Betalen staat nog niet aan.")
    if user.workspace.is_platform or user.workspace.plan == "free":
        raise HTTPException(status.HTTP_409_CONFLICT, "Dit account hoeft niet te betalen.")
    if terms.must_accept(db, user):
        raise HTTPException(status.HTTP_428_PRECONDITION_REQUIRED, "Ga eerst akkoord met de gebruiksvoorwaarden.")
    if billing.can_switch(user.workspace):
        raise HTTPException(status.HTTP_409_CONFLICT, "Je hebt al een abonnement. Je kunt overstappen naar een ander pakket.")
    try:
        billing.check_logins_fit(db, user.workspace, body.plan)
    except billing.BillingError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    try:
        url = billing.start_checkout(user.workspace, body.plan, user.email, currency=body.currency,
                                     interval=body.interval)
    except billing.BillingError as e:
        db.rollback()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    db.commit()
    return {"checkout_url": url}


class SwitchIn(BaseModel):
    plan: str = Field(pattern=r"^(basic|pro|max)$")


@router.post("/billing/switch")
@limiter.limit("5/minute")
def switch(request: Request, body: SwitchIn, user: User = Depends(_owner), db: Session = Depends(get_db)):
    """Move a running subscription to another plan. checkout_url: pay the difference there first."""
    if not billing.billing_enabled():
        raise HTTPException(status.HTTP_409_CONFLICT, "Betalen staat nog niet aan.")
    if terms.must_accept(db, user):
        raise HTTPException(status.HTTP_428_PRECONDITION_REQUIRED, "Ga eerst akkoord met de gebruiksvoorwaarden.")
    # Locked, so that a payment reported by Mollie at the same moment waits its turn.
    ws = db.get(Workspace, user.workspace_id, with_for_update=True, populate_existing=True)
    try:
        url = billing.switch_plan(db, ws, body.plan)
    except billing.BillingError as e:
        db.rollback()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY if e.status else status.HTTP_409_CONFLICT, str(e)) from e
    return {"checkout_url": url}


@router.post("/billing/cancel")
def cancel(user: User = Depends(_owner), db: Session = Depends(get_db)):
    try:
        billing.cancel(db, user.workspace)
    except billing.BillingError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    return billing.summary(user.workspace)


@router.post("/billing/webhook")
async def webhook(request: Request, db: Session = Depends(get_db)):
    """Mollie calls this with a payment id whenever a payment changes."""
    if not billing.billing_enabled():
        return Response(status_code=200)
    raw = (await request.body()).decode("utf-8", "replace")
    pid = (parse_qs(raw).get("id") or [""])[0]
    if not re.fullmatch(r"tr_[A-Za-z0-9]{1,60}", pid):   # it becomes part of an address at Mollie
        return Response(status_code=200)
    try:
        result = await run_in_threadpool(billing.handle_payment, db, pid)
        log.info("Mollie payment %s: %s", pid, result)
    except (billing.BillingError, KeyError, ValueError):
        log.warning("Mollie webhook for %s could not be processed", pid)
        return Response(status_code=500)   # Mollie retries later
    return Response(status_code=200)


# ---------- AVG/GDPR: a business can take its data along, and delete its account ----------

# Secrets that never leave the database, not even in a business's own export.
SECRET_COLUMNS = {"password_hash", "token_encrypted", "totp_secret", "recovery_codes", "totp_last_step"}


def _row(obj) -> dict:
    out = {}
    for attr in sa_inspect(obj).mapper.column_attrs:
        if attr.key in SECRET_COLUMNS:
            continue
        v = getattr(obj, attr.key)
        out[attr.key] = v.isoformat() if isinstance(v, datetime) else (v.value if hasattr(v, "value") else v)
    return out


@router.get("/account/export")
@limiter.limit("3/minute")
def export(request: Request, user: User = Depends(_owner), db: Session = Depends(get_db)):
    """Everything this business stored in the app, as one JSON file."""
    data = {"exported_at": datetime.now(timezone.utc).isoformat(), "workspace": _row(user.workspace), "tables": {}}
    for mapper in Base.registry.mappers:
        cls = mapper.class_
        if issubclass(cls, (TenantScoped, SharedOrOwn)):
            data["tables"][cls.__tablename__] = [
                _row(o) for o in db.scalars(select(cls).where(cls.workspace_id == user.workspace_id)).all()]
    data["tables"]["waitlist_entries"] = [_row(e) for e in privacy.waitlist_entries_of(db, user.workspace_id)]
    return data


class AccountUpdate(BaseModel):
    business_name: str = Field(min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL)
    password: str = Field(max_length=200)


@router.get("/account")
def account(user: User = Depends(_owner)):
    return {"business_name": user.workspace.name, "email": user.email, "username": user.username}


@router.put("/account")
@limiter.limit("5/minute")
def update_account(request: Request, body: AccountUpdate, background: BackgroundTasks, user: User = Depends(_owner),
                   db: Session = Depends(get_db)):
    """Correct the business name or the owner's e-mail address (the right to rectification)."""
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Je wachtwoord klopt niet.")
    name = body.business_name.strip()
    if len(name) < 2:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Vul de naam van je bedrijf in.")
    old, new = user.email, (body.email or "").strip().lower() or user.email
    ws = user.workspace
    if new != old:
        with scoped(db, None):   # addresses are unique across all businesses
            taken = db.scalar(select(User.id).where(User.id != user.id, or_(func.lower(User.email) == new,
                                                                           func.lower(User.username) == new)))
        if taken:
            raise HTTPException(status.HTTP_409_CONFLICT, "Dit e-mailadres kan niet gebruikt worden.")
        if old and user.username == login_name(old):   # people who signed up log in with their address
            user.username = login_name(new)
        user.email = new
        # A "forgot password" link sent to the old address must stop working.
        db.execute(delete(LoginLink).where(LoginLink.user_id == user.id))
        if old:
            background.add_task(
                mail.send, old, "Je e-mailadres bij LootTracker is gewijzigd",
                "Hallo,\n\nHet e-mailadres van je LootTracker-account is zojuist gewijzigd. Vanaf nu gebruiken we "
                "dit adres niet meer.\n\nWas jij dit niet? Neem dan meteen contact met ons op.\n")
    ws.name = name
    db.commit()
    background.add_task(billing.update_customer, ws.billing_customer_id, name, new)
    return {"business_name": ws.name, "email": user.email, "username": user.username}


FILE_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


@router.get("/account/export/{kind}")
@limiter.limit("10/minute")
def export_file(request: Request, kind: Literal["xlsx", "docx"], user: User = Depends(_owner),
                db: Session = Depends(get_db)):
    """The administration as an Excel workbook (everything) or a Word report (to read or print)."""
    # Loaded only when someone downloads: these libraries take memory the small server can use better.
    from app.services.administration.collect import collect
    if kind == "xlsx":
        from app.services.administration.excel import build
    else:
        from app.services.administration.word import build
    admin = collect(db, user.workspace)
    name = re.sub(r"[^a-z0-9]+", "-", user.workspace.name.lower()).strip("-")[:60] or "bedrijf"
    return Response(build(admin), media_type=FILE_TYPES[kind], headers={
        "Content-Disposition": f'attachment; filename="administratie-{name}-{admin.made_at:%Y-%m-%d}.{kind}"'})


class DeleteAccountIn(BaseModel):
    confirm_name: str = Field(max_length=120)


@router.post("/account/delete")
@limiter.limit("3/minute")
def delete_account(request: Request, body: DeleteAccountIn, response: Response, user: User = Depends(_owner),
                   db: Session = Depends(get_db)):
    """Delete this business and all its data for good. Type the business name to confirm."""
    ws = user.workspace
    if ws.is_platform:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Het account van de beheerder kan niet zo verwijderd worden.")
    if body.confirm_name.strip() != ws.name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Typ de naam van je bedrijf precies over om te bevestigen.")
    try:
        billing.cancel(db, ws)
    except billing.BillingError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e) + " Je account is niet verwijderd.") from e
    wid = ws.id
    privacy.delete_workspace(db, wid)
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    log.info("Workspace %s deleted by its owner", wid)
    return {"ok": True}
