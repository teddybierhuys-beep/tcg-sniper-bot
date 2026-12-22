"""What each subscription includes, and what it costs per currency and billing period.

The plans are Basic, Plus and Max. Plus is stored as "pro", its name when it was introduced.
They differ in four things besides the AI Analyst (see billing.ai_limit):
- logins: how many people of the business can log in
- watches: how many shop links (one product at one shop) the business can follow at the same time
- release_mode: the fast "new set" checking mode
- connections: automatic links with sales platforms (Whatnot today; more platforms later)

A trial gets Plus, so people try everything. The platform workspace and "free" workspaces have no
limits. Limits only stop adding new things: nothing a business already has is ever deleted.
"""
from fastapi import HTTPException, status

from app.core.config import get_settings
from app.models import Workspace

CURRENCIES = ("EUR", "GBP", "USD")
INTERVALS = ("month", "year")
PLANS = {"basic": "Basis", "pro": "Plus", "max": "Max"}   # key -> name customers see, smallest first

LIMITS: dict[str, dict] = {
    "basic": {"logins": 1, "watches": 25, "release_mode": False, "connections": False},
    "pro": {"logins": 5, "watches": 250, "release_mode": True, "connections": True},
    "max": {"logins": 5, "watches": None, "release_mode": True, "connections": True},
    "unlimited": {"logins": 10, "watches": None, "release_mode": True, "connections": True},
}

FEATURE_MESSAGES = {
    "release_mode": "De release-modus zit in Plus en Max. Kies een van die twee op de pagina Abonnement om hem te gebruiken.",
    "connections": "Koppelingen met verkoopplatforms zitten in Plus en Max. Kies een van die twee op de pagina Abonnement.",
}


def tier(ws: Workspace) -> str:
    if ws.is_platform or ws.plan == "free":
        return "unlimited"
    return ws.plan if ws.plan in PLANS else "pro"   # a trial gets Plus


def limits(ws: Workspace) -> dict:
    return LIMITS[tier(ws)]


def require_feature(ws: Workspace, feature: str) -> None:
    if not limits(ws)[feature]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, FEATURE_MESSAGES[feature])


def _upgrade_hint(ws: Workspace, what: str) -> str:
    """The plans that allow more `what` than this one: "Plus of Max", "Max", or "" for none."""
    now = limits(ws)[what]
    bigger = [PLANS[k] for k in PLANS if LIMITS[k][what] is None or LIMITS[k][what] > now]
    return " of ".join(bigger)


def check_room(ws: Workspace, what: str, current: int) -> None:
    """Raise when adding one more `what` (logins | watches) would go over the plan's limit."""
    limit = limits(ws)[what]
    if limit is not None and current >= limit:
        bigger = _upgrade_hint(ws, what)
        if what == "logins":
            msg = f"Je abonnement heeft {limit} {'login' if limit == 1 else 'logins'}."
            if bigger:
                msg += f" Met {bigger} kunnen meer mensen inloggen."
        else:
            msg = f"Je volgt al {current} winkellinks, het maximum van je abonnement. Zet er een uit"
            msg += f" of kies {bigger} om er meer te volgen." if bigger else " om een andere te volgen."
        raise HTTPException(status.HTTP_403_FORBIDDEN, msg)


# ---------- prices ----------

def monthly_cents(plan: str, currency: str) -> int:
    cfg = get_settings()
    return {
        ("basic", "EUR"): cfg.price_basic_cents, ("pro", "EUR"): cfg.price_pro_cents,
        ("max", "EUR"): cfg.price_max_cents,
        ("basic", "GBP"): cfg.price_basic_gbp_cents, ("pro", "GBP"): cfg.price_pro_gbp_cents,
        ("max", "GBP"): cfg.price_max_gbp_cents,
        ("basic", "USD"): cfg.price_basic_usd_cents, ("pro", "USD"): cfg.price_pro_usd_cents,
        ("max", "USD"): cfg.price_max_usd_cents,
    }[(plan, currency)]


def list_cents(plan: str, currency: str, interval: str) -> int:
    months = get_settings().yearly_months_paid if interval == "year" else 1
    return monthly_cents(plan, currency) * months


def price_cents(plan: str, currency: str = "EUR", interval: str = "month", discount_pct: int = 0) -> int:
    """What one payment costs: the list price minus the workspace's locked-in discount."""
    full = list_cents(plan, currency, interval)
    return full - (full * max(0, min(discount_pct, 100)) + 50) // 100


def price_table(discount_pct: int = 0) -> dict:
    """{currency: {plan: {interval: {"list": cents, "price": cents}}}} for the subscription page."""
    return {cur: {plan: {iv: {"list": list_cents(plan, cur, iv), "price": price_cents(plan, cur, iv, discount_pct)}
                         for iv in INTERVALS} for plan in PLANS} for cur in CURRENCIES}


def founder_terms(customers_before: int) -> tuple[bool, int]:
    """(founder, discount_pct) for a new business, given how many businesses signed up before it."""
    cfg = get_settings()
    if customers_before < cfg.launch_offer_count:
        return True, cfg.founder_discount_pct
    return False, 0
