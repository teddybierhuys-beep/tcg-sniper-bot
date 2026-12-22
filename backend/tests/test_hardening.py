"""Protection found missing in the full scan of December 2026: each test is an attack or a mistake that
used to work."""
import statistics
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.base import AdapterError
from app.core.config import get_settings
from app.core.middleware import MAX_BODY_BYTES
from app.core.rate_limit import limiter
from app.core.security import hash_password, verify_password
from app.database.tenancy import scoped, set_workspace
from app.main import app
from app.models import (
    MonitoringMethod, Notification, Product, ProductPlan, ProductWatchlist, ScannerLog, Shop, StockSnapshot, StockStatus,
    Workspace,
)
from app.scanners.http import PoliteClient, is_public, same_site
from app.scanners.runner import scan_shop
from app.services import billing
from tests.conftest import PASSWORD
from tests.test_scanner import FakeShop, page
from tests.test_workspaces import _product, owner, signup_on, two_shops  # noqa: F401  (fixtures)


@pytest.fixture
def shop(db):
    with scoped(db, None):
        s = Shop(name="Fake Shop", website="https://www.fake.example", country="NL",
                 monitoring_method=MonitoringMethod.public_page, adapter_key="structured_data",
                 automation_permitted=True, terms_checked_at=datetime.now(timezone.utc), scan_interval_minutes=15)
        db.add(s)
        db.commit()
        return s


# ---------- one business can't see or change what another sees ----------

def test_targets_and_notes_are_private_per_business(owner, two_shops, db):  # noqa: F811
    a, b = two_shops
    pid = _product(db)
    url = f"/api/products/{pid}"
    assert owner.patch(url, json={"expected_resale_cents": 9900, "notes": "van de baas"}).status_code == 200
    assert a.patch(url, json={"expected_resale_cents": 5000, "target_price_cents": 3000}).status_code == 200
    seen = {n: c.get(url).json() for n, c in (("owner", owner), ("a", a), ("b", b))}
    assert [seen[n]["expected_resale_cents"] for n in ("owner", "a", "b")] == [9900, 5000, None]
    assert [seen[n]["notes"] for n in ("owner", "a", "b")] == ["van de baas", None, None]
    assert [seen[n]["editable"] for n in ("owner", "a", "b")] == [True, False, False]


def test_customer_can_not_rename_or_switch_a_shared_product(owner, two_shops, db):  # noqa: F811
    a, _ = two_shops
    pid = _product(db)
    assert a.patch(f"/api/products/{pid}", json={"is_monitored": False}).status_code == 403
    r = a.put(f"/api/products/{pid}", json={"name": "Gekaapt", "language": "NL", "target_price_cents": 100})
    assert r.status_code == 200 and r.json()["target_price_cents"] == 100
    assert owner.get(f"/api/products/{pid}").json()["name"] == "Shared ETB"


def test_own_products_stay_private_and_editable(owner, two_shops):  # noqa: F811
    a, b = two_shops
    r = a.post("/api/products", json={"name": "Geheim product", "language": "NL", "target_price_cents": 1500})
    assert r.status_code == 201 and r.json()["own"] and r.json()["editable"] and r.json()["target_price_cents"] == 1500
    pid = r.json()["id"]
    for other in (owner, b):
        assert "Geheim product" not in other.get("/api/products").text
        assert other.get(f"/api/products/{pid}").status_code == 404
    # The same name can be used by everyone, without hearing that somebody else has it too.
    assert b.post("/api/products", json={"name": "Geheim product", "language": "NL"}).status_code == 201
    assert a.patch(f"/api/products/{pid}", json={"is_monitored": True}).status_code == 200
    assert a.delete(f"/api/products/{pid}").status_code == 204


def test_own_observations_do_not_reach_others(owner, two_shops, db, shop):  # noqa: F811
    a, b = two_shops
    pid = _product(db)
    a.post(f"/api/market/{pid}/observations", json={"source": "other", "kind": "completed_sale", "price_cents": 5_000_000})
    w = a.post(f"/api/products/{pid}/watchlists", json={"shop_id": shop.id}).json()
    a.post(f"/api/watchlists/{w['id']}/manual-check", json={"stock_status": "in_stock", "price_cents": 1, "note": "geheim"})
    assert a.get(f"/api/market/{pid}").json()["completed_sales"]["count"] == 1
    assert "geheim" in a.get("/api/scanner/logs").text
    for other in (owner, b):
        assert other.get(f"/api/market/{pid}").json()["completed_sales"] is None
        assert "geheim" not in other.get("/api/scanner/logs").text
        assert other.get("/api/overview").json()["counts"]["products_in_stock"] == 0


def test_product_in_use_by_another_business_is_not_deleted(owner, two_shops, db):  # noqa: F811
    a, _ = two_shops
    pid = _product(db)
    assert a.post("/api/simple/purchase", json={"product_id": pid, "quantity": 1, "unit_price_cents": 100}).status_code < 300
    assert owner.delete(f"/api/products/{pid}").status_code == 409


# ---------- the scanner ----------

def test_product_link_must_be_on_the_shops_website(two_shops, db, shop):  # noqa: F811
    a, _ = two_shops
    pid = _product(db)
    for url in ("http://127.0.0.1:8000/intern", "http://169.254.169.254/latest", "https://fake.example.evil.example/p",
                "https://evil.example/?fake.example", "https://fake.example@evil.example/p", "https://fake.example:5432/"):
        assert a.post(f"/api/products/{pid}/watchlists", json={"shop_id": shop.id, "product_url": url}).status_code == 422, url
    assert a.post(f"/api/products/{pid}/watchlists",
                  json={"shop_id": shop.id, "product_url": "https://fake.example/p/etb"}).status_code == 201


def test_same_site_and_public_addresses():
    assert same_site("https://shop.fake.example/p", "https://www.fake.example")
    assert not same_site("https://notfake.example/p", "https://fake.example")
    for host in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1", "localhost"):
        assert not is_public(host), host
    assert is_public("1.1.1.1")


def test_redirect_to_another_website_is_not_followed():
    seen = []

    def handler(req):
        seen.append(str(req.url))
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"Location": "http://10.0.0.1/geheim"})
    c = PoliteClient(transport=httpx.MockTransport(handler), sleep=lambda s: None)
    with pytest.raises(AdapterError, match="another website"):
        c.get("https://fake.example/p")
    assert not any("10.0.0.1" in u for u in seen)
    c.close()


def test_page_linked_by_customers_only_counts_for_them(db, shop):
    set_workspace(db, None)
    db.add_all([Workspace(id=2, name="A"), Workspace(id=3, name="B")])
    p = Product(name="ETB", language="EN", is_monitored=True)
    db.add(p); db.flush()
    db.add(ProductWatchlist(workspace_id=1, product_id=p.id, shop_id=shop.id, product_url="https://fake.example/p/etb"))
    db.add(ProductWatchlist(workspace_id=2, product_id=p.id, shop_id=shop.id, product_url="https://fake.example/p/anders"))
    db.commit()
    fake = FakeShop()
    fake.pages = {"/p/etb": (200, page("OutOfStock", "54.99")), "/p/anders": (200, page("InStock", "1.00"))}
    http = PoliteClient(transport=httpx.MockTransport(fake.handler), sleep=lambda s: None)
    assert scan_shop(db, shop, http).succeeded == 2
    with scoped(db, 3):
        assert [s.price_cents for s in db.query(StockSnapshot)] == [5499]
        assert db.query(ScannerLog).count() == 1
    with scoped(db, 2):
        assert {s.price_cents for s in db.query(StockSnapshot)} == {5499, 100}
    # A page that the shop refuses, linked by one customer, does not stop the shop for everyone.
    fake.pages["/p/anders"] = (403, "nee")
    s = scan_shop(db, shop, http)
    assert not s.blocked and s.succeeded == 1
    with scoped(db, 2):
        assert not db.query(ProductWatchlist).one().is_active
        assert any("Volgen gestopt" in n.title for n in db.query(Notification))
    http.close()


# ---------- logging in ----------

def test_long_passwords_work_and_count_completely():
    long = "é" * 60
    h = hash_password(long)
    assert verify_password(long, h) and not verify_password(long[:-1] + "e", h)
    assert verify_password("x" * 72, hash_password("x" * 72))


def test_response_time_does_not_reveal_accounts(auth_client):
    def seconds(name):
        out = []
        limiter.reset()
        for _ in range(2):
            t = time.perf_counter()
            assert TestClient(app).post("/api/auth/login", json={"username": name, "password": "wrong-one"}).status_code == 401
            out.append(time.perf_counter() - t)
        return statistics.median(out)
    seconds("warm-up")
    assert seconds("nobody") > 0.4 * seconds("trainer")


def test_new_password_disables_open_links(auth_client):
    u = auth_client.post("/api/team/users", json={"username": "hulp"}).json()
    c = TestClient(app)
    assert c.get(f"/api/auth/link/{u['link_code']}").status_code == 200
    assert auth_client.put(f"/api/team/users/{u['id']}/password", json={"new_password": PASSWORD}).status_code < 300
    assert c.get(f"/api/auth/link/{u['link_code']}").status_code != 200


# ---------- strange input ----------

def test_oversized_requests_are_refused(client):
    huge = b"x" * (MAX_BODY_BYTES + 1)
    json_type = {"Content-Type": "application/json"}
    assert client.post("/api/auth/login", content=huge, headers=json_type).status_code == 413
    assert client.post("/api/auth/login", content=iter([huge[:1000], huge]), headers=json_type).status_code == 413


@pytest.mark.parametrize("method,path,body", [
    ("GET", f"/api/products/{2**70}", None), ("DELETE", f"/api/shops/{2**40}", None),
    ("POST", "/api/products", {"name": "a\x00b", "language": "EN"}),
    ("GET", "/api/products?q=%00", None),
])
def test_impossible_values_are_not_a_server_error(auth_client, method, path, body):
    c = TestClient(app, raise_server_exceptions=False)
    c.cookies = auth_client.cookies
    assert c.request(method, path, json=body).status_code < 500


# ---------- paying ----------

def _mollie(payments: dict, calls: list) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path.removeprefix("/v2")))
        if req.method == "GET":
            return httpx.Response(200, json=payments[req.url.path.rsplit("/", 1)[1]])
        if req.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(201, json={"id": f"sub_{sum(m == 'POST' for m, _ in calls)}"})
    return httpx.Client(base_url="https://api.mollie.test/v2", transport=httpx.MockTransport(handler))


def _paid(kind: str, day: int, plan: str | None = None) -> dict:
    return {"status": "paid", "sequenceType": kind, "paidAt": f"2026-12-{day}T10:00:00+00:00",
            "metadata": {"workspace_id": 3, **({"plan": plan} if plan else {})}}


@pytest.fixture
def payer(db):
    set_workspace(db, None)
    ws = Workspace(id=3, name="Betaler", plan="trial", billing_customer_id="cst_1")
    db.add(ws)
    db.commit()
    return ws


def test_switching_plan_ends_the_old_subscription(db, payer):
    calls = []
    m = _mollie({"tr_1": _paid("first", 10, "basic"), "tr_2": _paid("first", 20, "pro")}, calls)
    billing.handle_payment(db, "tr_1", m)
    billing.handle_payment(db, "tr_2", m)
    assert (payer.plan, payer.billing_subscription_id) == ("pro", "sub_2")
    assert [c for c in calls if c[0] == "DELETE"] == [("DELETE", "/customers/cst_1/subscriptions/sub_1")]
    billing.handle_payment(db, "tr_1", m)   # Mollie reports the old payment again (for example a refund)
    assert (payer.plan, payer.billing_subscription_id) == ("pro", "sub_2")


def test_late_messages_do_not_revive_a_cancelled_subscription(db, payer):
    calls = []
    m = _mollie({"tr_1": _paid("first", 10, "basic"), "tr_2": _paid("recurring", 20),
                 "tr_3": {**_paid("recurring", 21), "status": "failed"}}, calls)
    billing.handle_payment(db, "tr_1", m)
    billing.cancel(db, payer, m)
    for pid in ("tr_1", "tr_2", "tr_3"):
        billing.handle_payment(db, pid, m)
        assert payer.status == "cancelled"
    assert sum(c[0] == "POST" for c in calls) == 1


def test_webhook_only_accepts_payment_numbers(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    asked = []
    monkeypatch.setattr("app.services.billing.handle_payment", lambda db, pid, *a: asked.append(pid))
    client.post("/api/billing/webhook", data={"id": "tr_1/../../customers"})
    assert asked == []


# ---------- upgrading the live database ----------

def test_migration_moves_targets_to_the_owners_business(db):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from app.database.session import engine
    from tests.conftest import BACKEND
    db.close()
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["database_url"] = str(engine.url.render_as_string(hide_password=False))
    command.downgrade(cfg, "c7e3a9d1f5b2")
    now = "2026-12-01 10:00:00"
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO products (name, language, target_price_cents, notes, is_monitored, priority, "
                          "is_demo, desired_quantity, created_at, updated_at) "
                          f"VALUES ('ETB', 'EN', 4500, 'bewaren', true, 3, false, 4, '{now}', '{now}')"))
        conn.execute(text(f"INSERT INTO shops (name, website, country, monitoring_method, connection_status, "
                          "automation_permitted, scan_interval_minutes, consecutive_failures, is_demo, created_at, updated_at) "
                          f"VALUES ('S', 'https://s.example', 'NL', 'manual', 'active', false, 15, 0, false, '{now}', '{now}')"))
        conn.execute(text("INSERT INTO stock_snapshots (product_id, shop_id, observed_at, stock_status, currency, source, is_demo) "
                          f"VALUES (1, 1, '{now}', 'in_stock', 'EUR', 'manual', false)"))
    command.upgrade(cfg, "head")
    set_workspace(db, 1)
    plan = db.query(ProductPlan).one()
    assert (plan.workspace_id, plan.target_price_cents, plan.notes, plan.desired_quantity) == (1, 4500, "bewaren", 4)
    assert db.query(Product).one().target_price_cents == 4500
    assert db.query(StockSnapshot).one().stock_status == StockStatus.in_stock


def test_overview_counts_per_day(db, shop):
    set_workspace(db, None)
    p = Product(name="ETB", language="EN")
    db.add(p); db.flush()
    now = datetime.now(timezone.utc)
    for i, state in enumerate((StockStatus.in_stock, StockStatus.out_of_stock, StockStatus.in_stock)):
        db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, observed_at=now - timedelta(days=1, seconds=i),
                             stock_status=state, source="test"))
    db.commit()
    set_workspace(db, 1)
    from app.services.overview import build_overview
    days = build_overview(db)["charts"]["stock_availability"]
    assert sum(d["observations"] for d in days) == 3 and sum(d["in_stock"] for d in days) == 2


def test_cleanup_removes_only_old_log_lines_and_expired_logins(db, shop):
    from app.models import ScanResult, UserSession
    from app.services.scheduler import _cleanup_job
    set_workspace(db, None)
    now = datetime.now(timezone.utc)
    for days in (1, 200):
        db.add(ScannerLog(shop_id=shop.id, started_at=now - timedelta(days=days), result=ScanResult.success))
    db.commit()
    _cleanup_job()
    assert db.query(ScannerLog).count() == 1 and db.query(UserSession).count() == 0


def test_lists_give_the_same_answer_as_one_product(auth_client, shop):
    """Lists read everything at once, the page of one product reads only that product."""
    for i in range(3):
        pid = auth_client.post("/api/products", json={"name": f"P{i}", "language": "EN", "expected_resale_cents": 9000,
                                                      "target_price_cents": 4000}).json()["id"]
        for price in range(i * 3):
            auth_client.post(f"/api/market/{pid}/observations", json={
                "source": "other", "kind": "completed_sale" if price % 2 else "asking", "price_cents": 7000 + price * 100})
        w = auth_client.post(f"/api/products/{pid}/watchlists", json={"shop_id": shop.id}).json()
        for price in range(i):
            auth_client.post(f"/api/watchlists/{w['id']}/manual-check", json={"stock_status": "in_stock", "price_cents": 5000 + price})
    for p in auth_client.get("/api/products").json():
        assert p == auth_client.get(f"/api/products/{p['id']}").json()
    for o in auth_client.get("/api/opportunities").json():
        assert o == auth_client.get(f"/api/opportunities/{o['product_id']}").json()
    for m in auth_client.get("/api/market").json():
        one = auth_client.get(f"/api/market/{m['product_id']}").json()
        assert {k: v for k, v in m.items() if k in one} == {k: v for k, v in one.items() if k in m}
    stock = auth_client.get("/api/stock").json()
    assert sorted(s["observations"] for s in stock) == [0, 1, 2]
