"""Subscriptions: trial period, paid plans through Mollie, and the AI question allowance.

- Without MOLLIE_API_KEY billing is off: every workspace has full access.
- The platform workspace (the app owner's own business) and "free" workspaces are never billed.
- A trial gives full access until trial_ends_at. Paid access lasts until paid_until, which every
  successful monthly payment moves forward. Cancelling keeps access until paid_until.
- Mollie's webhook only sends a payment id; the payment itself is always fetched from Mollie, so a
  forged webhook call cannot grant access.
- Switching plans while a subscription runs: a bigger plan starts right away, after paying the
  difference for the rest of the period; a smaller plan starts with the next payment. The payment
  day never changes.
- This app never stores card or bank details: Mollie's own payment page handles them.
"""
import logging
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select

from app.core.config import get_settings
from app.database.tenancy import scoped
from app.models import ProductWatchlist, User, Workspace
from app.services import plans

log = logging.getLogger(__name__)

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
        "plan_limits": {k: plans.LIMITS[k] for k in plans.PLANS},
        "next_plan": ws.next_plan, "period_end": end.isoformat() if (end := period_end(ws)) else None,
        "upgrade_cents": {k: upgrade_cents(ws, k) for k in plans.PLANS} if can_switch(ws) else None,
        "ai": ai_allowance(ws), "support_email": cfg.support_email or None,
    }


# ---------- AI allowance ----------

def ai_limit(ws: Workspace) -> int:
    if ws.is_platform or ws.plan == "free":
        return -1
    cfg = get_settings()
    return {"trial": cfg.ai_limit_trial, "basic": cfg.ai_limit_basic, "pro": cfg.ai_limit_pro,
            "max": cfg.ai_limit_max}.get(ws.plan, 0)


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
                           "De AI-analist zit niet in je abonnement. Kies Plus of Max om hem te gebruiken.")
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
    if plan not in plans.PLANS:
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
        "description": f"LootTracker {plans.PLANS[plan]} - eerste {'jaar' if interval == 'year' else 'maand'}",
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


def _subscription_terms(ws: Workspace, plan: str) -> dict:
    """What a subscription at Mollie says about the plan. Mollie copies the metadata to its payments."""
    return {"amount": _amount(price_cents(ws, plan), ws.currency), "description": f"LootTracker {plans.PLANS[plan]}",
            "metadata": {"workspace_id": ws.id, "plan": plan, "currency": ws.currency, "interval": ws.billing_interval}}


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
    if meta.get("kind") == "upgrade":
        return _handle_upgrade(db, ws, payment, client)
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
        if first and meta.get("plan") in plans.PLANS:
            plan = meta["plan"]
            if ws.billing_subscription_id and ws.status != "cancelled":
                _stop_subscription(ws, client)   # switching plans: never pay for two subscriptions
                ws.billing_subscription_id = None
                db.commit()
            ws.currency, ws.billing_interval = currency, interval
            body = {**_subscription_terms(ws, plan), "interval": mollie_interval,
                    "startDate": _add_month(paid_at.date(), months).isoformat()}
            if hook := _webhook_url():
                body["webhookUrl"] = hook
            sub = _call("POST", f"/customers/{ws.billing_customer_id}/subscriptions", client, json=body)
            ws.billing_subscription_id = sub["id"]
            ws.billing_started_at = paid_at
            _set_plan(db, ws, plan)
            ws.status = "active"
        elif ws.status != "cancelled":   # a last payment that was already on its way changes nothing
            ws.status = "active"
            # Only a payment that was made for the smaller plan starts it: an older payment may arrive late.
            if ws.next_plan and meta.get("plan") == ws.next_plan:
                _set_plan(db, ws, ws.next_plan)
    elif status in ("failed", "expired", "canceled") and payment.get("sequenceType") == "recurring" \
            and ws.status != "cancelled":
        ws.status = "past_due"
    db.commit()
    return status or "unknown"


def cancel(db, ws: Workspace, client: httpx.Client | None = None) -> None:
    if ws.billing_customer_id and ws.billing_subscription_id and ws.status != "cancelled":
        _stop_subscription(ws, client)
    ws.status = "cancelled"
    ws.next_plan = None
    db.commit()


# ---------- switching plans while a subscription runs ----------

MIN_PAYMENT_CENTS = 100   # a smaller difference is not worth a payment


def period_end(ws: Workspace) -> datetime | None:
    """When the next payment is due (paid_until is a few days later, to give payments time)."""
    return _aware(ws.paid_until) - GRACE if ws.paid_until else None


def can_switch(ws: Workspace, now: datetime | None = None) -> bool:
    end = period_end(ws)
    return bool(ws.billing_subscription_id and ws.status == "active" and ws.plan in plans.PLANS
                and end and end > (now or datetime.now(timezone.utc)))


def _is_bigger(plan: str, than: str) -> bool:
    order = list(plans.PLANS)
    return order.index(plan) > order.index(than)


def upgrade_cents(ws: Workspace, plan: str, now: datetime | None = None) -> int:
    """What moving to a bigger plan costs today: the price difference for the rest of the period."""
    if not _is_bigger(plan, ws.plan):
        return 0
    now, end = now or datetime.now(timezone.utc), period_end(ws)
    start = datetime.combine(_add_month(end.date(), -_period(ws.billing_interval)[1]), end.timetz())
    left = min(max((end - now) / (end - start), 0), 1)
    return round((price_cents(ws, plan) - price_cents(ws, ws.plan)) * left)


def check_logins_fit(db, ws: Workspace, plan: str) -> None:
    """A plan with fewer logins can only be chosen once the extra logins are removed."""
    with scoped(db, ws.id):
        logins = db.scalar(select(func.count(User.id))) or 0
    allowed = plans.LIMITS[plan]["logins"]
    if logins > allowed:
        raise BillingError(f"{plans.PLANS[plan]} heeft {allowed} {'login' if allowed == 1 else 'logins'} en je hebt er nu "
                           f"{logins}. Verwijder eerst de logins die je niet meer nodig hebt.")


def _set_plan(db, ws: Workspace, plan: str) -> None:
    """Start a plan. Shop links above its limit are switched off, oldest links stay on; none are deleted."""
    ws.plan, ws.next_plan = plan, None
    limit = plans.limits(ws)["watches"]
    if limit is not None:
        with scoped(db, ws.id):
            for w in db.scalars(select(ProductWatchlist).where(ProductWatchlist.is_active)
                                .order_by(ProductWatchlist.id).offset(limit)).all():
                w.is_active = False


def _change_subscription(ws: Workspace, plan: str, client: httpx.Client | None) -> None:
    """The next payments are for `plan`. The payment day stays the same."""
    _call("PATCH", f"/customers/{ws.billing_customer_id}/subscriptions/{ws.billing_subscription_id}", client,
          json=_subscription_terms(ws, plan))


def switch_plan(db, ws: Workspace, plan: str, client: httpx.Client | None = None) -> str | None:
    """Move a running subscription to another plan. Returns the address of Mollie's payment page when
    something has to be paid first; the plan then starts when Mollie reports the payment."""
    if plan not in plans.PLANS:
        raise BillingError("Onbekend abonnement.")
    if not can_switch(ws):
        raise BillingError("Overstappen kan nu niet, omdat je laatste betaling nog niet rond is. Probeer het later opnieuw.")
    check_logins_fit(db, ws, plan)
    if _is_bigger(plan, ws.plan):
        cents = upgrade_cents(ws, plan)
        if cents >= MIN_PAYMENT_CENTS:
            origin = get_settings().frontend_origin.rstrip("/")
            hook = _webhook_url()
            payment = _call("POST", "/payments", client, json={
                "amount": _amount(cents, ws.currency), "redirectUrl": f"{origin}/abonnement?betaald=1",
                "description": f"LootTracker {plans.PLANS[plan]} - rest van deze periode",
                "metadata": {"workspace_id": ws.id, "plan": plan, "kind": "upgrade"},
                **({"webhookUrl": hook} if hook else {})})
            return payment["_links"]["checkout"]["href"]
        _change_subscription(ws, plan, client)
        _set_plan(db, ws, plan)
    else:   # smaller, or back to the current plan after choosing a smaller one
        _change_subscription(ws, plan, client)
        ws.next_plan = None if plan == ws.plan else plan
    db.commit()
    return None


def _handle_upgrade(db, ws: Workspace, payment: dict, client: httpx.Client | None) -> str:
    """The difference for a bigger plan was paid (or not). Safe to repeat."""
    status, plan = payment.get("status") or "unknown", payment["metadata"].get("plan")
    if status == "paid" and plan in plans.PLANS:
        paid_at = datetime.fromisoformat(payment["paidAt"].replace("Z", "+00:00"))
        if ws.billing_started_at and paid_at <= _aware(ws.billing_started_at):
            pass   # reported again, for example after a refund
        elif ws.plan not in plans.PLANS or not _is_bigger(plan, ws.plan):
            log.warning("Upgrade payment %s for workspace %s was not needed: refund it", payment.get("id"), ws.id)
        else:
            if ws.billing_subscription_id and ws.status != "cancelled":
                _change_subscription(ws, plan, client)
            _set_plan(db, ws, plan)
            ws.billing_started_at = paid_at
    db.commit()
    return status
