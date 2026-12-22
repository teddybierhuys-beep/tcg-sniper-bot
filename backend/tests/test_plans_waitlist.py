"""Basic, Plus ("pro") and Max limits, prices per currency and period, founders, and the public waiting list."""
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.database.tenancy import scoped
from app.main import app
from app.models import PokemonSet, Product, ProductWatchlist, Shop, WaitlistEntry, Workspace
from app.services import billing, plans, releases
from tests.test_workspaces import _signup


@pytest.fixture
def signup_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "signup_enabled", True)


def _set_plan(db, name: str, plan: str) -> Workspace:
    with scoped(db, None):
        ws = db.query(Workspace).filter(Workspace.name == name).one()
        ws.plan = plan
        db.commit()
        return ws


# ---------- prices ----------

def test_prices_per_currency_period_and_discount():
    assert plans.price_cents("basic", "EUR", "month") == 1500
    assert plans.price_cents("pro", "GBP", "month") == 2600
    assert plans.price_cents("basic", "USD", "year") == 16000          # 10 months for a year
    assert plans.price_cents("basic", "EUR", "month", 20) == 1200      # founder discount
    table = plans.price_table(20)
    assert table["USD"]["pro"]["year"] == {"list": 32000, "price": 25600}
    assert table["EUR"]["max"]["month"] == {"list": 5000, "price": 4000}


def test_checkout_uses_currency_interval_and_founder_discount(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    monkeypatch.setattr(get_settings(), "frontend_origin", "https://app.example")
    sent = {}

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/payments") and req.method == "POST":
            sent["payment"] = json.loads(req.content)
            return httpx.Response(201, json={"_links": {"checkout": {"href": "https://pay.example/1"}}})
        if req.url.path.endswith("/payments/tr_9"):
            return httpx.Response(200, json={"id": "tr_9", "status": "paid", "sequenceType": "first",
                                             "paidAt": "2026-12-18T10:00:00+00:00",
                                             "metadata": {"workspace_id": 3, "plan": "basic", "currency": "GBP",
                                                          "interval": "year"}})
        if req.url.path.endswith("/subscriptions"):
            sent["subscription"] = json.loads(req.content)
            return httpx.Response(201, json={"id": "sub_9"})
        return httpx.Response(404, json={"detail": "nope"})

    client = httpx.Client(base_url="https://api.mollie.test/v2", transport=httpx.MockTransport(handler))
    with scoped(db, None):
        ws = Workspace(id=3, name="Founder", plan="trial", founder=True, discount_pct=20, billing_customer_id="cst_1")
        db.add(ws)
        db.commit()
        billing.start_checkout(ws, "basic", None, client, currency="GBP", interval="year")
        assert sent["payment"]["amount"] == {"currency": "GBP", "value": "104.00"}   # £13 x 10 - 20%
        assert billing.handle_payment(db, "tr_9", client) == "paid"
    assert sent["subscription"]["interval"] == "12 months"
    assert sent["subscription"]["amount"] == {"currency": "GBP", "value": "104.00"}
    assert ws.currency == "GBP" and ws.billing_interval == "year" and ws.plan == "basic"
    assert billing._aware(ws.paid_until) > datetime(2027, 12, 18, tzinfo=timezone.utc)


# ---------- what Basic, Plus and Max include ----------

def test_basic_has_one_login_plus_has_five(auth_client, signup_on, db):
    shop = _signup("Kaarten A", "a@example.com")
    _set_plan(db, "Kaarten A", "basic")
    r = shop.post("/api/team/users", json={"username": "helper1"})
    assert r.status_code == 403 and "Plus of Max" in r.json()["detail"]
    _set_plan(db, "Kaarten A", "pro")
    for i in range(4):
        assert shop.post("/api/team/users", json={"username": f"helper{i}"}).status_code == 201
    assert shop.post("/api/team/users", json={"username": "helper9"}).status_code == 403
    _set_plan(db, "Kaarten A", "max")
    r = shop.post("/api/team/users", json={"username": "helper9"})
    assert r.status_code == 403 and "Met" not in r.json()["detail"]   # no bigger plan to suggest


def test_release_mode_and_whatnot_link_are_plus(auth_client, signup_on, db):
    shop = _signup("Kaarten A", "a@example.com")
    assert shop.post("/api/simple/release-mode", json={"days": 2}).status_code == 200   # trial = Plus
    _set_plan(db, "Kaarten A", "basic")
    assert shop.post("/api/simple/release-mode", json={"days": 2}).status_code == 403
    assert shop.post("/api/simple/release-mode", json={"days": 0}).status_code == 200   # switching off is fine
    r = shop.post("/api/whatnot/connect", json={"token": "wn_pat_tk_abcdefghijkl"})
    assert r.status_code == 403 and "Plus" in r.json()["detail"]
    _set_plan(db, "Kaarten A", "max")
    assert shop.post("/api/simple/release-mode", json={"days": 2}).status_code == 200


def _shop_with_products(db, count: int) -> tuple[int, list[int]]:
    with scoped(db, None):
        s = Shop(name="Winkel", website="https://winkel.example", country="NL")
        db.add(s)
        products = [Product(name=f"Box {i}", language="EN") for i in range(count)]
        db.add_all(products)
        db.commit()
        return s.id, [p.id for p in products]


def test_basic_follows_at_most_25_links(auth_client, signup_on, db):
    shop = _signup("Kaarten A", "a@example.com")
    _set_plan(db, "Kaarten A", "basic")
    sid, pids = _shop_with_products(db, 26)
    for pid in pids[:25]:
        assert shop.post(f"/api/products/{pid}/watchlists", json={"shop_id": sid}).status_code == 201
    r = shop.post(f"/api/products/{pids[25]}/watchlists", json={"shop_id": sid})
    assert r.status_code == 403 and "Plus of Max" in r.json()["detail"]
    usage = shop.get("/api/billing").json()
    assert usage["usage"]["watches"] == 25 and usage["limits"]["watches"] == 25


def test_plus_stops_at_its_limit_and_max_does_not(auth_client, signup_on, db):
    shop = _signup("Kaarten A", "a@example.com")
    sid, pids = _shop_with_products(db, 252)
    wid = _set_plan(db, "Kaarten A", "pro").id
    with scoped(db, wid):
        db.add_all([ProductWatchlist(product_id=pid, shop_id=sid) for pid in pids[:250]])
        db.commit()
    r = shop.post(f"/api/products/{pids[250]}/watchlists", json={"shop_id": sid})
    assert r.status_code == 403 and "kies Max" in r.json()["detail"]
    _set_plan(db, "Kaarten A", "max")
    for pid in pids[250:]:
        assert shop.post(f"/api/products/{pid}/watchlists", json={"shop_id": sid}).status_code == 201
    data = shop.get("/api/billing").json()
    assert data["usage"]["watches"] == 252 and data["limits"]["watches"] is None


def test_release_does_not_go_over_the_plan(auth_client, signup_on, db):
    """Links that are off don't count, so a release may not switch on more than the plan allows."""
    _signup("Kaarten A", "a@example.com")
    wid = _set_plan(db, "Kaarten A", "basic").id
    sid, pids = _shop_with_products(db, 30)
    with scoped(db, None):
        pset = PokemonSet(name="Nieuwe set", code="NIEUW", language="EN", region="EU")
        db.add(pset)
        db.flush()
        for p in db.query(Product).filter(Product.id.in_(pids)):
            p.set_id, p.monitor_on_release = pset.id, True
        db.commit()
    with scoped(db, wid):
        db.add_all([ProductWatchlist(product_id=pid, shop_id=sid, is_active=i < 3) for i, pid in enumerate(pids)])
        db.commit()
        releases.activate(db, releases.ensure_schedule(db, pset))
        assert db.query(ProductWatchlist).filter(ProductWatchlist.is_active).count() == 25


def test_max_can_be_bought(db, monkeypatch):
    sent = {}

    def handler(req: httpx.Request) -> httpx.Response:
        sent.update(json.loads(req.content))
        return httpx.Response(201, json={"_links": {"checkout": {"href": "https://pay.example/1"}}})

    client = httpx.Client(base_url="https://api.mollie.test/v2", transport=httpx.MockTransport(handler))
    billing.start_checkout(Workspace(id=3, name="x", billing_customer_id="cst_1", discount_pct=0), "max", None, client)
    assert sent["amount"] == {"currency": "EUR", "value": "50.00"} and sent["metadata"]["plan"] == "max"
    assert "Max" in sent["description"]


def test_platform_workspace_has_no_limits(auth_client):
    data = auth_client.get("/api/billing").json()
    assert data["limits"]["release_mode"] and data["limits"]["watches"] is None


# ---------- waiting list ----------

def _join(email: str, ref: str | None = None, **kw):
    body = {"email": email, "language": "en", "country": "GB", "platforms": ["whatnot", "ebay", "nonsense"],
            "monthly_sales": "500-2000", "consent": True, **kw}
    if ref:
        body["ref"] = ref
    return TestClient(app).post("/api/waitlist", json=body)


def test_waitlist_join_position_and_referrals(auth_client, db):
    first = _join("first@example.com").json()
    assert first["position"] == 1 and first["total"] == 1 and first["referrals"] == 0
    assert first["share_url"].endswith(f"/waitlist?ref={first['code']}")
    second = _join("second@example.com").json()
    assert second["position"] == 2
    for i in range(3):
        assert _join(f"friend{i}@example.com", ref=second["code"]).status_code == 201
    assert _join("sixth@example.com").status_code == 429                              # rate limited per address
    me = TestClient(app).get(f"/api/waitlist/me/{second['code']}").json()
    assert me["referrals"] == 3 and me["position"] == 1 and me["bonus_days"] == 30   # moved past "first"
    with scoped(db, None):
        e = db.query(WaitlistEntry).filter(WaitlistEntry.email == "first@example.com").one()
        assert e.platforms == "whatnot,ebay"     # unknown platform names are dropped


def test_waitlist_never_shows_someone_elses_code(auth_client):
    _join("Same@Example.com")
    again = _join("same@example.com")
    assert again.status_code == 201 and again.json() == {"already": True, "email_sent": False}


def test_waitlist_needs_consent(auth_client):
    assert _join("x@example.com", consent=False).status_code == 422
    assert TestClient(app).get("/api/waitlist/me/NOPE1234").status_code == 404


def test_referral_reward_is_added_when_account_is_created(auth_client, signup_on, db, monkeypatch):
    monkeypatch.setattr(limiter, "enabled", False)   # more than 5 sign-ups from one test address
    me = _join("seller@example.com").json()
    for i in range(7):
        _join(f"f{i}@example.com", ref=me["code"])
    _signup("Seller", "seller@example.com")
    with scoped(db, None):
        ws = db.query(Workspace).filter(Workspace.name == "Seller").one()
        days = (ws.trial_ends_at - ws.created_at).days
        entry = db.query(WaitlistEntry).filter(WaitlistEntry.email == "seller@example.com").one()
    assert entry.converted_workspace_id == ws.id and entry.bonus_days_granted == 60   # 7 referrals = 2 x 30 days
    assert days in (149, 150)                                                          # 90 founder days + 60


def test_waitlist_overview_is_for_the_app_owner_only(auth_client, signup_on):
    _join("a1@example.com")
    data = auth_client.get("/api/waitlist/admin").json()
    assert data["total"] == 1 and data["by_country"] == {"GB": 1} and data["by_platform"]["whatnot"] == 1
    shop = _signup("Kaarten A", "a@example.com")
    assert shop.get("/api/waitlist/admin").status_code == 403
    assert TestClient(app).get("/api/waitlist/stats").json()["founder_places_left"] == 99
