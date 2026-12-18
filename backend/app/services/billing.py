"""Subscriptions: trial period, paid plans through Mollie, and the AI question allowance.

- Without MOLLIE_API_KEY billing is off: every workspace has full access.
- The platform workspace (the app owner's own business) and "free" workspaces are never billed.
- A trial gives full access until trial_ends_at. Paid access lasts until paid_until, which every
  successful monthly payment moves forward. Cancelling keeps access until paid_until.
- Mollie's webhook only sends a payment id; the payment itself is always fetched from Mollie, so a
  forged webhook call cannot grant access.
- This app never stores card or bank details: Mollie's own payment page handles them.
"""
import logging
from datetime import date, datetime, timedelta, timezone

import httpx

from app.core.config import get_settings
from app.models import Workspace

log = logging.getLogger(__name__)

PLANS = {"basic": "Basis", "pro": "Pro"}
GRACE = timedelta(days=3)


class BillingError(Exception):
    pass


def billing_enabled() -> bool:
    return bool(get_settings().mollie_api_key)


def _aware(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def price_cents(plan: str) -> int:
    cfg = get_settings()
    return {"basic": cfg.price_basic_cents, "pro": cfg.price_pro_cents}[plan]


def has_access(ws: Workspace, now: datetime | None = None) -> bool:
    if not billing_enabled() or ws.is_platform or ws.plan == "free":
        return True
    now = now or datetime.now(timezone.utc)
    if ws.plan == "trial":
        return bool(ws.trial_ends_at and now < _aware(ws.trial_ends_at))
    paid_until = _aware(ws.paid_until)
    return bool(paid_until and now < paid_until)


def summary(ws: Workspace) -> dict:
    cfg = get_settings()
    return {
        "billing_enabled": billing_enabled(), "plan": ws.plan, "status": ws.status, "is_platform": ws.is_platform,
        "has_access": has_access(ws),
        "trial_ends_at": _aware(ws.trial_ends_at).isoformat() if ws.trial_ends_at else None,
        "paid_until": _aware(ws.paid_until).isoformat() if ws.paid_until else None,
        "has_subscription": bool(ws.billing_subscription_id) and ws.status != "cancelled",
        "prices": {"basic": cfg.price_basic_cents, "pro": cfg.price_pro_cents},
        "ai": ai_allowance(ws), "support_email": cfg.support_email or None,
    }


# ---------- AI allowance ----------

def ai_limit(ws: Workspace) -> int:
    if ws.is_platform or ws.plan == "free":
        return -1
    cfg = get_settings()
    return {"trial": cfg.ai_limit_trial, "basic": cfg.ai_limit_basic, "pro": cfg.ai_limit_pro}.get(ws.plan, 0)


def ai_allowance(ws: Workspace, today: date | None = None) -> dict:
    month = (today or datetime.now(timezone.utc).date()).strftime("%Y-%m")
    used = ws.ai_questions_used if ws.ai_month == month else 0
    limit = ai_limit(ws)
    return {"limit": limit, "used": used, "left": None if limit < 0 else max(limit - used, 0)}


def use_ai_question(ws: Workspace, today: date | None = None) -> None:
    """Count one AI question; raises BillingError when this month's allowance is used up."""
    month = (today or datetime.now(timezone.utc).date()).strftime("%Y-%m")
    if ws.ai_month != month:
        ws.ai_month, ws.ai_questions_used = month, 0
    limit = ai_limit(ws)
    if 0 <= limit <= ws.ai_questions_used:
        raise BillingError("Je hebt deze maand al je AI-vragen gebruikt." if limit else
                           "De AI-analist zit niet in je abonnement. Kies Pro om hem te gebruiken.")
    ws.ai_questions_used += 1


# ---------- Mollie ----------

def _client() -> httpx.Client:
    cfg = get_settings()
    return httpx.Client(base_url=cfg.mollie_api_base, timeout=15,
                        headers={"Authorization": f"Bearer {cfg.mollie_api_key}"})


def _call(method: str, path: str, client: httpx.Client | None = None, **kw) -> dict:
    own = client is None
    client = client or _client()
    try:
        r = client.request(method, path, **kw)
    except httpx.HTTPError as e:
        raise BillingError("Mollie is niet bereikbaar. Probeer het zo nog eens.") from e
    finally:
        if own:
            client.close()
    if r.status_code == 204:
        return {}
    data = r.json() if r.content else {}
    if r.status_code >= 400:
        log.warning("Mollie %s %s -> %s: %s", method, path, r.status_code, data.get("detail"))
        raise BillingError(f"Mollie weigerde het verzoek: {data.get('detail', r.status_code)}")
    return data


def _amount(cents: int) -> dict:
    return {"currency": "EUR", "value": f"{cents / 100:.2f}"}


def _webhook_url() -> str | None:
    origin = get_settings().frontend_origin.rstrip("/")
    return f"{origin}/api/billing/webhook" if origin.startswith("https://") else None


def start_checkout(ws: Workspace, plan: str, email: str | None, client: httpx.Client | None = None) -> str:
    """Create the first payment (which also gives Mollie permission for the monthly payments) and
    return the address of Mollie's payment page."""
    if plan not in PLANS:
        raise BillingError("Onbekend abonnement.")
    if not ws.billing_customer_id:
        customer = _call("POST", "/customers", client, json={
            "name": ws.name, **({"email": email} if email else {}), "metadata": {"workspace_id": ws.id}})
        ws.billing_customer_id = customer["id"]
    origin = get_settings().frontend_origin.rstrip("/")
    payload = {
        "amount": _amount(price_cents(plan)), "customerId": ws.billing_customer_id, "sequenceType": "first",
        "description": f"TCG Sniper {PLANS[plan]} - eerste maand", "redirectUrl": f"{origin}/abonnement?betaald=1",
        "metadata": {"workspace_id": ws.id, "plan": plan},
    }
    if hook := _webhook_url():
        payload["webhookUrl"] = hook
    payment = _call("POST", "/payments", client, json=payload)
    return payment["_links"]["checkout"]["href"]


def _add_month(d: date) -> date:
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def handle_payment(db, payment_id: str, client: httpx.Client | None = None) -> str:
    """Process a Mollie webhook call: fetch the payment and update the workspace. Safe to repeat."""
    payment = _call("GET", f"/payments/{payment_id}", client)
    meta = payment.get("metadata") or {}
    ws = db.get(Workspace, int(meta["workspace_id"])) if meta.get("workspace_id") else None
    if ws is None:
        return "ignored"
    status = payment.get("status")
    if status == "paid":
        paid_at = datetime.fromisoformat(payment.get("paidAt", "").replace("Z", "+00:00")) if payment.get("paidAt") \
            else datetime.now(timezone.utc)
        until = datetime.combine(_add_month(paid_at.date()), paid_at.timetz()) + GRACE
        if not ws.paid_until or _aware(ws.paid_until) < until:
            ws.paid_until = until
        if payment.get("sequenceType") == "first" and meta.get("plan") in PLANS:
            plan = meta["plan"]
            if not ws.billing_subscription_id or ws.status == "cancelled":
                body = {"amount": _amount(price_cents(plan)), "interval": "1 month",
                        "startDate": _add_month(paid_at.date()).isoformat(),
                        "description": f"TCG Sniper {PLANS[plan]}", "metadata": {"workspace_id": ws.id, "plan": plan}}
                if hook := _webhook_url():
                    body["webhookUrl"] = hook
                sub = _call("POST", f"/customers/{ws.billing_customer_id}/subscriptions", client, json=body)
                ws.billing_subscription_id = sub["id"]
            ws.plan = plan
        ws.status = "active"
    elif status in ("failed", "expired", "canceled") and payment.get("sequenceType") == "recurring":
        ws.status = "past_due"
    db.commit()
    return status or "unknown"


def cancel(db, ws: Workspace, client: httpx.Client | None = None) -> None:
    if ws.billing_customer_id and ws.billing_subscription_id and ws.status != "cancelled":
        _call("DELETE", f"/customers/{ws.billing_customer_id}/subscriptions/{ws.billing_subscription_id}", client)
    ws.status = "cancelled"
    db.commit()
