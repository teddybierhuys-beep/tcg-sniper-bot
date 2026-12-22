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
from app.services import plans

log = logging.getLogger(__name__)

PLANS = {"basic": "Basis", "pro": "Pro"}
GRACE = timedelta(days=3)


class BillingError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status   # Mollie's HTTP status, when it answered


def billing_enabled() -> bool:
    return bool(get_settings().mollie_api_key)


def _aware(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def price_cents(ws: Workspace, plan: str, currency: str | None = None, interval: str | None = None) -> int:
    """What this workspace pays per period for `plan`, including its locked-in founder discount."""
    return plans.price_cents(plan, currency or ws.currency, interval or ws.billing_interval, ws.discount_pct)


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
        "prices": plans.price_table(ws.discount_pct), "currency": ws.currency, "interval": ws.billing_interval,
        "founder": ws.founder, "discount_pct": ws.discount_pct, "limits": plans.limits(ws),
        "plan_limits": {k: plans.LIMITS[k] for k in ("basic", "pro")},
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
        raise BillingError(f"Mollie weigerde het verzoek: {data.get('detail', r.status_code)}", r.status_code)
    return data


def _amount(cents: int, currency: str = "EUR") -> dict:
    return {"currency": currency, "value": f"{cents / 100:.2f}"}


def _period(interval: str) -> tuple[str, int]:
    """Mollie's interval text and the number of months one payment covers."""
    return ("12 months", 12) if interval == "year" else ("1 month", 1)


def _webhook_url() -> str | None:
    origin = get_settings().frontend_origin.rstrip("/")
    return f"{origin}/api/billing/webhook" if origin.startswith("https://") else None


def start_checkout(ws: Workspace, plan: str, email: str | None, client: httpx.Client | None = None,
                   currency: str = "EUR", interval: str = "month") -> str:
    """Create the first payment (which also gives Mollie permission for the later payments) and
    return the address of Mollie's payment page."""
    if plan not in PLANS:
        raise BillingError("Onbekend abonnement.")
    if currency not in plans.CURRENCIES or interval not in plans.INTERVALS:
        raise BillingError("Onbekende valuta of betaalperiode.")
    if not ws.billing_customer_id:
        customer = _call("POST", "/customers", client, json={
            "name": ws.name, **({"email": email} if email else {}), "metadata": {"workspace_id": ws.id}})
        ws.billing_customer_id = customer["id"]
    origin = get_settings().frontend_origin.rstrip("/")
    payload = {
        "amount": _amount(price_cents(ws, plan, currency, interval), currency), "customerId": ws.billing_customer_id,
        "sequenceType": "first", "redirectUrl": f"{origin}/abonnement?betaald=1",
        "description": f"LootTracker {PLANS[plan]} - eerste {'jaar' if interval == 'year' else 'maand'}",
        "metadata": {"workspace_id": ws.id, "plan": plan, "currency": currency, "interval": interval},
    }
    if hook := _webhook_url():
        payload["webhookUrl"] = hook
    payment = _call("POST", "/payments", client, json=payload)
    return payment["_links"]["checkout"]["href"]


def update_customer(customer_id: str | None, name: str, email: str | None, client: httpx.Client | None = None) -> None:
    """Pass a corrected name or address on to Mollie. Best effort: the app's own data is leading."""
    if not customer_id or not billing_enabled():
        return
    try:
        _call("PATCH", f"/customers/{customer_id}", client, json={"name": name, **({"email": email} if email else {})})
    except BillingError:
        log.warning("Mollie customer could not be updated")


def _add_month(d: date, months: int = 1) -> date:
    y, m = d.year + (d.month - 1 + months) // 12, (d.month - 1 + months) % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def _stop_subscription(ws: Workspace, client: httpx.Client | None = None) -> None:
    """End the running subscription at Mollie. One that Mollie no longer knows is already stopped."""
    try:
        _call("DELETE", f"/customers/{ws.billing_customer_id}/subscriptions/{ws.billing_subscription_id}", client)
    except BillingError as e:
        if e.status not in (404, 410):
            raise


def handle_payment(db, payment_id: str, client: httpx.Client | None = None) -> str:
    """Process a Mollie webhook call: fetch the payment and update the workspace. Safe to repeat."""
    payment = _call("GET", f"/payments/{payment_id}", client)
    meta = payment.get("metadata") or {}
    ws = db.get(Workspace, int(meta["workspace_id"]), with_for_update=True) if meta.get("workspace_id") else None
    if ws is None:
        return "ignored"
    status = payment.get("status")
    first = payment.get("sequenceType") == "first"
    paid_at = datetime.fromisoformat(payment["paidAt"].replace("Z", "+00:00")) if payment.get("paidAt") \
        else datetime.now(timezone.utc)
    if status == "paid" and first and ws.billing_started_at and paid_at <= _aware(ws.billing_started_at):
        pass   # reported again (a repeat, or a refund): must not bring back an older or cancelled subscription
    elif status == "paid":
        interval = meta.get("interval") if meta.get("interval") in plans.INTERVALS else ws.billing_interval
        currency = meta.get("currency") if meta.get("currency") in plans.CURRENCIES else ws.currency
        mollie_interval, months = _period(interval)
        until = datetime.combine(_add_month(paid_at.date(), months), paid_at.timetz()) + GRACE
        if not ws.paid_until or _aware(ws.paid_until) < until:
            ws.paid_until = until
        if first and meta.get("plan") in PLANS:
            plan = meta["plan"]
            if ws.billing_subscription_id and ws.status != "cancelled":
                _stop_subscription(ws, client)   # switching plans: never pay for two subscriptions
                ws.billing_subscription_id = None
                db.commit()
            ws.currency, ws.billing_interval = currency, interval
            body = {"amount": _amount(price_cents(ws, plan), currency), "interval": mollie_interval,
                    "startDate": _add_month(paid_at.date(), months).isoformat(),
                    "description": f"LootTracker {PLANS[plan]}",
                    "metadata": {"workspace_id": ws.id, "plan": plan, "currency": currency, "interval": interval}}
            if hook := _webhook_url():
                body["webhookUrl"] = hook
            sub = _call("POST", f"/customers/{ws.billing_customer_id}/subscriptions", client, json=body)
            ws.billing_subscription_id = sub["id"]
            ws.billing_started_at = paid_at
            ws.plan = plan
            ws.status = "active"
        elif ws.status != "cancelled":   # a last payment that was already on its way changes nothing
            ws.status = "active"
    elif status in ("failed", "expired", "canceled") and payment.get("sequenceType") == "recurring" \
            and ws.status != "cancelled":
        ws.status = "past_due"
    db.commit()
    return status or "unknown"


def cancel(db, ws: Workspace, client: httpx.Client | None = None) -> None:
    if ws.billing_customer_id and ws.billing_subscription_id and ws.status != "cancelled":
        _stop_subscription(ws, client)
    ws.status = "cancelled"
    db.commit()
