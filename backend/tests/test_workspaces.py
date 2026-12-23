"""Selling the app to other businesses: every business only ever sees its own data."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.database.tenancy import TenancyError, scoped, set_workspace
from app.main import app
from app.models import (
    MonitoringMethod, Notification, Product, ProductWatchlist, PurchaseHistory, SalesPlatform, Shop, StockSnapshot,
    User, UserSettings, Workspace,
)
from app.scanners.http import PoliteClient
from app.scanners.runner import scan_shop
from app.services import billing
from app.services.platforms import compare, ensure_platforms, fees_cents
from tests.conftest import PASSWORD
from tests.test_scanner import FakeShop, page


@pytest.fixture
def signup_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "signup_enabled", True)


@pytest.fixture
def owner(auth_client):
    """The app owner (platform workspace 1), logged in."""
    return auth_client


def _signup(name: str, email: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/signup", json={"business_name": name, "email": email, "password": PASSWORD,
                                         "accept_terms": True, "business_use": True})
    assert r.status_code == 201, r.text
    return c


@pytest.fixture
def two_shops(owner, signup_on):
    return _signup("Kaarten A", "a@example.com"), _signup("Kaarten B", "b@example.com")


def _product(db) -> int:
    with scoped(db, None):
        p = Product(name="Shared ETB", language="EN")
        db.add(p)
        db.commit()
        return p.id


# ---------- sign-up ----------

def test_signup_is_off_by_default(owner):
    r = TestClient(app).post("/api/auth/signup", json={"business_name": "XY", "email": "x@example.com",
                                                       "password": PASSWORD, "accept_terms": True, "business_use": True})
    assert r.status_code == 403


def test_signup_needs_terms_and_unique_email(owner, signup_on):
    c = TestClient(app)
    body = {"business_name": "Kaarten A", "email": "a@example.com", "password": PASSWORD, "accept_terms": False,
            "business_use": True}
    assert c.post("/api/auth/signup", json=body).status_code == 422
    _signup("Kaarten A", "a@example.com")
    body["accept_terms"] = True
    assert TestClient(app).post("/api/auth/signup", json={**body, "email": "A@example.com"}).status_code == 409


def test_signup_creates_own_workspace_with_trial(two_shops, db):
    a, _ = two_shops
    st = a.get("/api/auth/status").json()
    assert st["authenticated"] and st["workspace_name"] == "Kaarten A" and not st["is_platform_admin"]
    with scoped(db, None):
        ws = db.query(Workspace).filter_by(name="Kaarten A").one()
        assert ws.plan == "trial" and not ws.is_platform and ws.trial_ends_at and ws.terms_accepted_at
        assert db.query(SalesPlatform).filter_by(workspace_id=ws.id).count() == 5
    # log in again with the e-mail address
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": "A@Example.com", "password": PASSWORD}).status_code == 200


# ---------- isolation ----------

def test_businesses_never_see_each_others_data(two_shops, db):
    a, b = two_shops
    pid = _product(db)
    lot = a.post("/api/inventory/lots", json={"product_id": pid, "quantity": 3, "unit_price_cents": 4000})
    assert lot.status_code == 201, lot.text
    lot_id = lot.json()["id"]
    a.post("/api/suppliers", json={"name": "Groothandel X"})
    a.put("/api/settings", json={**a.get("/api/settings").json(), "min_profit_cents": 1234})

    # B sees nothing of A
    assert b.get("/api/inventory").json()["lots"] == []
    assert [s["name"] for s in b.get("/api/suppliers").json()] == []
    assert [u["username"] for u in b.get("/api/team/users").json()] == ["b@example.com"]
    assert b.get("/api/settings").json()["min_profit_cents"] != 1234
    # ... and cannot reach A's rows by id
    assert b.post(f"/api/inventory/lots/{lot_id}/sales", json={"quantity": 1, "sale_price_cents": 5000,
                                                               "platform": "ebay"}).status_code == 404
    assert b.delete(f"/api/inventory/lots/{lot_id}").status_code == 404
    # A still has everything
    assert len(a.get("/api/inventory").json()["lots"]) == 1
    # B may use the same supplier name: names are per business
    assert b.post("/api/suppliers", json={"name": "Groothandel X"}).status_code == 201


def test_team_and_logins_stay_inside_the_business(two_shops):
    a, b = two_shops
    r = a.post("/api/team/users", json={"username": "helper_a"})
    assert r.status_code == 201
    assert b.post("/api/team/users", json={"username": "helper_a"}).status_code == 409   # usernames are global
    users_b = b.get("/api/team/users").json()
    assert all(u["username"] != "helper_a" for u in users_b)
    assert b.post(f"/api/team/users/{r.json()['id']}/link").status_code == 404


def test_shared_catalogue_only_changed_by_app_owner(owner, two_shops, db):
    a, _ = two_shops
    pid = _product(db)
    assert a.delete(f"/api/products/{pid}").status_code == 403
    assert a.post("/api/shops", json={"name": "Nep", "website": "https://nep.example", "country": "NL"}).status_code == 403
    assert a.post("/api/demo/seed").status_code == 403
    assert owner.get(f"/api/products/{pid}").status_code == 200


def test_unscoped_writes_without_workspace_are_refused():
    with SessionLocal() as s:
        s.add(UserSettings())
        with pytest.raises(TenancyError):
            s.flush()


def test_writing_into_another_workspace_is_refused(db):
    with scoped(db, None):
        db.add(Workspace(id=2, name="Other"))
        db.commit()
    db.add(UserSettings(workspace_id=2))
    with pytest.raises(TenancyError):
        db.flush()


# ---------- shared scanner ----------

def test_one_check_per_page_and_alerts_for_every_business(db):
    fake = FakeShop()
    http = PoliteClient(transport=httpx.MockTransport(fake.handler), sleep=lambda s: None)
    set_workspace(db, None)
    db.add(Workspace(id=2, name="Other"))
    shop = Shop(name="Fake Shop", website="https://fake.example", country="NL",
                monitoring_method=MonitoringMethod.public_page, adapter_key="structured_data",
                automation_permitted=True, terms_checked_at=datetime.now(timezone.utc), scan_interval_minutes=15)
    product = Product(name="Test ETB", language="EN", is_monitored=True)
    db.add_all([shop, product]); db.flush()
    for wid, limit in ((1, 2), (2, None)):
        db.add(ProductWatchlist(workspace_id=wid, product_id=product.id, shop_id=shop.id, max_per_order=limit,
                                product_url="https://fake.example/p/etb"))
    db.commit()
    fake.pages["/p/etb"] = (200, page("InStock", "54.99"))
    summary = scan_shop(db, shop, http)
    assert summary.checked == 1 and fake.requests.count("/p/etb") == 1
    assert db.query(StockSnapshot).count() == 1
    notes = {n.workspace_id: n.body for n in db.query(Notification)}
    assert set(notes) == {1, 2} and "Maximaal 2 per bestelling" in notes[1] and "Maximaal" not in notes[2]
    with scoped(db, 2):
        assert db.query(Notification).count() == 1
    http.close()


# ---------- billing ----------

def test_trial_end_blocks_data_but_not_billing(two_shops, db, monkeypatch):
    a, _ = two_shops
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    assert a.get("/api/inventory").status_code == 200
    with scoped(db, None):
        ws = db.query(Workspace).filter_by(name="Kaarten A").one()
        ws.trial_ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert a.get("/api/inventory").status_code == 402
    assert a.get("/api/billing").json()["has_access"] is False
    assert a.get("/api/auth/status").json()["has_access"] is False
    # without Mollie (billing off) everyone has access
    monkeypatch.setattr(get_settings(), "mollie_api_key", "")
    assert a.get("/api/inventory").status_code == 200


def test_mollie_first_payment_starts_subscription(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    monkeypatch.setattr(get_settings(), "frontend_origin", "https://app.example")
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        if req.url.path.endswith("/payments/tr_1"):
            return httpx.Response(200, json={"id": "tr_1", "status": "paid", "sequenceType": "first",
                                             "paidAt": "2026-12-18T10:00:00+00:00",
                                             "metadata": {"workspace_id": 3, "plan": "pro"}})
        if req.url.path.endswith("/subscriptions"):
            return httpx.Response(201, json={"id": "sub_1"})
        return httpx.Response(404, json={"detail": "nope"})

    client = httpx.Client(base_url="https://api.mollie.test/v2", transport=httpx.MockTransport(handler))
    with scoped(db, None):
        ws = Workspace(id=3, name="Betaler", plan="trial", billing_customer_id="cst_1",
                       trial_ends_at=datetime.now(timezone.utc) - timedelta(days=1))
        db.add(ws); db.commit()
        assert not billing.has_access(ws)
        assert billing.handle_payment(db, "tr_1", client) == "paid"
        assert billing.handle_payment(db, "tr_1", client) == "paid"   # repeated webhook: no second subscription
    assert ws.plan == "pro" and ws.billing_subscription_id == "sub_1"
    assert billing._aware(ws.paid_until) > datetime(2027, 1, 18, tzinfo=timezone.utc)
    assert [c for c in calls if c[0] == "POST"] == [("POST", "/v2/customers/cst_1/subscriptions")]


def test_ai_allowance_per_plan(db):
    ws = Workspace(name="x", plan="basic")
    with pytest.raises(billing.BillingError):
        billing.use_ai_question(ws)
    ws.plan = "trial"
    for _ in range(get_settings().ai_limit_trial):
        billing.use_ai_question(ws)
    with pytest.raises(billing.BillingError):
        billing.use_ai_question(ws)
    assert billing.ai_allowance(Workspace(name="p", is_platform=True, plan="free"))["limit"] == -1


# ---------- platforms ----------

def test_platform_fees_and_comparison(db):
    rows = ensure_platforms(db)
    whatnot = next(p for p in rows if p.key == "whatnot")
    # 8% of 50,00 = 4,00 + 2,9% of 55,00 (incl. shipping) = 1,60 + 0,30
    assert fees_cents(whatnot, 5000, 500) == 400 + 160 + 30
    cm = next(p for p in rows if p.key == "cardmarket")
    cm.commission_cap_cents = 100
    assert fees_cents(cm, 5000) == 100
    res = compare(rows, 5000, cost_cents=4000)
    assert res[0]["net_cents"] >= res[-1]["net_cents"] and res[0]["profit_cents"] == res[0]["net_cents"] - 4000


def test_platform_api_keeps_whatnot_calculator_in_sync(owner):
    rows = owner.get("/api/platforms").json()
    w = next(p for p in rows if p["key"] == "whatnot")
    r = owner.put(f"/api/platforms/{w['id']}", json={**w, "commission_pct": 7.5})
    assert r.status_code == 200
    assert float(owner.get("/api/settings").json()["whatnot_commission_pct"]) == 7.5
    res = owner.post("/api/platforms/compare", json={"price_cents": 5000}).json()["results"]
    assert {r["key"] for r in res} >= {"whatnot", "cardmarket", "ebay", "vinted"}


# ---------- admin, export and delete ----------

def test_admin_overview_only_for_app_owner(owner, two_shops):
    a, _ = two_shops
    assert a.get("/api/admin/workspaces").status_code == 403
    names = [w["name"] for w in owner.get("/api/admin/workspaces").json()["workspaces"]]
    assert names == ["Test shop", "Kaarten A", "Kaarten B"]


def test_export_and_delete_own_business(two_shops, db):
    a, b = two_shops
    pid = _product(db)
    a.post("/api/inventory/lots", json={"product_id": pid, "quantity": 1, "unit_price_cents": 100})
    data = a.get("/api/account/export").json()
    assert len(data["tables"]["purchase_history"]) == 1
    assert "password_hash" not in data["tables"]["users"][0]
    assert a.post("/api/account/delete", json={"confirm_name": "verkeerd"}).status_code == 400
    assert a.post("/api/account/delete", json={"confirm_name": "Kaarten A"}).status_code == 200
    with scoped(db, None):
        assert db.query(Workspace).filter_by(name="Kaarten A").count() == 0
        assert db.query(PurchaseHistory).count() == 0
        assert db.query(User).filter_by(email="a@example.com").count() == 0
    assert b.get("/api/inventory").status_code == 200


def test_forgot_password_never_reveals_accounts(owner, signup_on, monkeypatch):
    _signup("Kaarten A", "a@example.com")
    sent = []
    monkeypatch.setattr("app.services.mail.configured", lambda: True)
    monkeypatch.setattr("app.services.mail.send", lambda to, subject, text: sent.append((to, text)) or True)
    c = TestClient(app)
    assert c.post("/api/auth/forgot", json={"email": "nobody@example.com"}).json()["ok"]
    assert c.post("/api/auth/forgot", json={"email": "a@example.com"}).json()["ok"]
    assert len(sent) == 1 and sent[0][0] == "a@example.com" and "/welkom#" in sent[0][1]
    token = sent[0][1].split("/welkom#")[1].split()[0]
    assert c.post("/api/auth/link", json={"token": token, "new_password": "another-good-password"}).status_code == 200


# ---------- upgrading the live database ----------

def test_migration_moves_existing_data_into_owner_workspace(owner):
    """The live app has data from before workspaces: after the upgrade it all belongs to workspace 1
    (the app owner's business), and new businesses get their own, new workspace."""
    import os

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from app.database.base import Base
    from app.database.session import engine
    from tests.conftest import BACKEND

    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["database_url"] = os.environ["DATABASE_URL"]
    command.upgrade(cfg, "c41e2b7d9a10")
    now = "2026-12-01 10:00:00"
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (username, password_hash, is_owner, simple_mode, created_at, updated_at) "
                          f"VALUES ('Ethan', 'x', true, false, '{now}', '{now}')"))
        conn.execute(text(f"INSERT INTO user_settings (id, currency, country, timezone, theme, created_at, updated_at) "
                          f"VALUES (1, 'EUR', 'NL', 'Europe/Amsterdam', 'dark', '{now}', '{now}')"))
        conn.execute(text(f"INSERT INTO supplier_leads (name, status, verified, created_at, updated_at) "
                          f"VALUES ('Jan', 'lead', false, '{now}', '{now}')"))
    command.upgrade(cfg, "head")
    with SessionLocal() as s:
        ws = s.get(Workspace, 1)
        assert ws.is_platform and ws.plan == "free"
        assert s.scalar(text("SELECT workspace_id FROM users WHERE username = 'Ethan'")) == 1
        assert s.scalar(text("SELECT workspace_id FROM supplier_leads")) == 1
        s.add(Workspace(name="Nieuw"))
        s.commit()
        assert s.scalar(text("SELECT max(id) FROM workspaces")) == 2


# ---------- feedback and launch offer ----------

def test_feedback_reaches_app_owner_and_answer_goes_back(owner, two_shops):
    a, b = two_shops
    r = a.post("/api/feedback", json={"kind": "idea", "message": "Graag Cardmarket-import", "page": "/platformen"})
    assert r.status_code == 201
    assert b.get("/api/feedback").json() == []            # other businesses never see it
    assert a.get("/api/admin/feedback").status_code == 403
    inbox = owner.get("/api/admin/feedback").json()
    assert inbox["open"] == 1 and inbox["items"][0]["workspace"] == "Kaarten A"
    fid = inbox["items"][0]["id"]
    assert owner.put(f"/api/admin/feedback/{fid}", json={"status": "planned", "reply": "Komt eraan!"}).status_code == 200
    mine = a.get("/api/feedback").json()[0]
    assert mine["status"] == "planned" and mine["reply"] == "Komt eraan!"


def test_first_businesses_are_founders_with_three_months_and_discount(owner, signup_on, monkeypatch, db):
    monkeypatch.setattr(get_settings(), "launch_offer_count", 2)
    assert TestClient(app).get("/api/auth/offer").json() == {"trial_days": 90, "offer_places_left": 2, "offer_days": 90,
                                                             "founder_discount_pct": 20}
    for i in range(3):
        _signup(f"Winkel {i}", f"w{i}@example.com")
    with scoped(db, None):
        days = [(w.trial_ends_at - w.created_at).days for w in
                db.query(Workspace).filter(Workspace.is_platform.is_(False)).order_by(Workspace.id)]
    assert days[:2] == [89, 89] or days[:2] == [90, 90]
    assert days[2] in (13, 14)
    assert TestClient(app).get("/api/auth/offer").json()["offer_places_left"] == 0
    with scoped(db, None):
        founders = [(w.founder, w.discount_pct) for w in
                    db.query(Workspace).filter(Workspace.is_platform.is_(False)).order_by(Workspace.id)]
    assert founders == [(True, 20), (True, 20), (False, 0)]
