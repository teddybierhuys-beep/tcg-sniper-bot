"""Protection found missing in the full scan of December 2026: each test is an attack or a mistake that
used to work."""
import json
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
    User, Workspace,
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


def _shop_with_followers(db, shop, links: dict[int, int]) -> FakeShop:
    """`links`: how many pages each business follows. All pages work."""
    set_workspace(db, None)
    fake = FakeShop()
    for wid, count in links.items():
        if db.get(Workspace, wid) is None:
            db.add(Workspace(id=wid, name=f"B{wid}", plan="max"))
            db.flush()
        for i in range(count):
            p = Product(name=f"P{wid}-{i}", language="EN", is_monitored=True)
            db.add(p); db.flush()
            db.add(ProductWatchlist(workspace_id=wid, product_id=p.id, shop_id=shop.id,
                                    product_url=f"https://fake.example/{wid}/{i}"))
            fake.pages[f"/{wid}/{i}"] = (200, page("OutOfStock", "54.99"))
    db.commit()
    return fake


def test_one_big_customer_does_not_slow_down_the_others(db, shop):
    """Two sellers at one shop, 10 seconds per page: the small one keeps getting quick checks."""
    fake = _shop_with_followers(db, shop, {2: 150, 3: 10})
    clock = [datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)]
    waited = [0.0]

    def sleep(seconds):
        waited[0] += seconds
        clock[0] += timedelta(seconds=seconds)
    http = PoliteClient(transport=httpx.MockTransport(fake.handler), sleep=sleep, clock=lambda: waited[0])
    shop.scan_interval_minutes = 5
    reads = []
    for _ in range(8):
        before = len(fake.requests)
        s = scan_shop(db, shop, http, now_fn=lambda: clock[0], due_only=True)
        assert s.checked <= 30
        reads.append([r for r in fake.requests[before:] if r != "/robots.txt"])
        assert shop.next_scan_at.replace(tzinfo=timezone.utc) <= clock[0]   # still work to do: no pause
    # The small one is complete in its first turn, and after that every page again within two turns (10 minutes).
    assert all({f"/3/{i}" for i in range(10)} <= {r for turn in pair for r in turn} for pair in zip(reads, reads[1:]))
    big = [r for turn in reads for r in turn if r.startswith("/2/")]
    assert len(set(big[:150])) == 150    # the big one uses what is left and also gets round
    minutes = (clock[0] - datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)).total_seconds() / 60
    assert sum(map(len, reads)) / minutes <= 6.1   # never more than 6 pages per minute
    http.close()


def test_with_many_businesses_everyone_gets_a_turn(db, shop, monkeypatch):
    monkeypatch.setattr(get_settings(), "scanner_pages_per_turn", 4)
    fake = _shop_with_followers(db, shop, {wid: 5 for wid in range(2, 12)})
    http = PoliteClient(transport=httpx.MockTransport(fake.handler), sleep=lambda s: None)
    for _ in range(3):
        scan_shop(db, shop, http, due_only=True)
    assert {r.split("/")[1] for r in fake.requests if r != "/robots.txt"} == {str(w) for w in range(2, 12)}
    http.close()


def test_recently_checked_pages_wait_and_new_ones_do_not(db, shop):
    fake = _shop_with_followers(db, shop, {1: 2, 2: 1})
    http = PoliteClient(transport=httpx.MockTransport(fake.handler), sleep=lambda s: None)
    assert scan_shop(db, shop, http, due_only=True).checked == 3
    assert scan_shop(db, shop, http, due_only=True).checked == 0
    # One customer adds a wrong link: a page of the app owner is read along, so the shop stays "working".
    p = Product(name="Fout", language="EN", is_monitored=True)
    db.add(p); db.flush()
    db.add(ProductWatchlist(workspace_id=2, product_id=p.id, shop_id=shop.id, product_url="https://fake.example/fout"))
    db.commit()
    s = scan_shop(db, shop, http, due_only=True)
    assert (s.succeeded, s.failed) == (1, 1) and shop.consecutive_failures == 0
    http.close()


def test_pages_of_a_business_without_access_are_not_read(db, shop, monkeypatch):
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    fake = _shop_with_followers(db, shop, {1: 1, 2: 3})   # business 2 never paid
    http = PoliteClient(transport=httpx.MockTransport(fake.handler), sleep=lambda s: None)
    assert scan_shop(db, shop, http).checked == 1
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


# ---------- switching plans ----------

@pytest.fixture
def subscriber(db, payer, monkeypatch):
    """Halfway through a paid month of Plus."""
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    now = datetime.now(timezone.utc)
    payer.plan, payer.status, payer.billing_subscription_id = "pro", "active", "sub_1"
    end = now + timedelta(days=15)
    payer.paid_until, payer.billing_started_at = end + billing.GRACE, now - timedelta(days=15)
    db.commit()
    return payer


def _mollie_switch(payments: dict, sent: list) -> httpx.Client:
    def handler(req):
        if req.method == "GET":
            return httpx.Response(200, json=payments[req.url.path.rsplit("/", 1)[1]])
        sent.append((req.method, json.loads(req.content)))
        return httpx.Response(200, json={"id": "x", "_links": {"checkout": {"href": "https://pay.example/1"}}})
    return httpx.Client(base_url="https://api.mollie.test/v2", transport=httpx.MockTransport(handler))


def test_upgrade_costs_the_difference_and_starts_after_paying(db, subscriber):
    paid_until, sent = subscriber.paid_until, []
    payment = {"id": "tr_1", "status": "open", "metadata": {"workspace_id": 3, "plan": "max", "kind": "upgrade"}}
    m = _mollie_switch({"tr_1": payment}, sent)
    assert billing.switch_plan(db, subscriber, "max", m) == "https://pay.example/1"
    method, body = sent.pop()
    assert method == "POST" and body["metadata"] == payment["metadata"]
    assert 9 <= float(body["amount"]["value"]) <= 11        # half a month of the EUR 20 difference
    billing.handle_payment(db, "tr_1", m)                     # not paid yet
    assert subscriber.plan == "pro" and not sent
    payment |= {"status": "paid", "paidAt": datetime.now(timezone.utc).isoformat()}
    billing.handle_payment(db, "tr_1", m)
    assert subscriber.plan == "max" and subscriber.paid_until == paid_until   # same payment day
    assert [(x, b["amount"]["value"], b["metadata"]["plan"]) for x, b in sent] == [("PATCH", "50.00", "max")]
    subscriber.plan = "basic"                                 # went down later; an old payment is reported again
    billing.handle_payment(db, "tr_1", m)
    assert subscriber.plan == "basic" and len(sent) == 1


def test_downgrade_starts_with_the_next_payment(db, subscriber, shop):
    db.add_all(products := [Product(name=f"Box {i}", language="EN") for i in range(30)])
    db.flush()
    db.add_all([ProductWatchlist(workspace_id=3, product_id=p.id, shop_id=shop.id) for p in products])
    db.commit()
    active = db.query(ProductWatchlist).filter(ProductWatchlist.is_active)
    sent, soon = [], (datetime.now(timezone.utc) + timedelta(days=15)).isoformat()
    m = _mollie_switch({pid: {"id": pid, "status": "paid", "sequenceType": "recurring", "paidAt": soon,
                              "metadata": {"workspace_id": 3, "plan": plan}}
                        for pid, plan in (("tr_old", "pro"), ("tr_new", "basic"))}, sent)
    assert billing.switch_plan(db, subscriber, "basic", m) is None
    assert (subscriber.plan, subscriber.next_plan) == ("pro", "basic") and sent[-1][1]["amount"]["value"] == "15.00"
    billing.switch_plan(db, subscriber, "pro", m)             # changed their mind
    assert subscriber.next_plan is None and sent[-1][1]["amount"]["value"] == "30.00"
    billing.switch_plan(db, subscriber, "basic", m)
    billing.handle_payment(db, "tr_old", m)                   # a payment for Plus that arrives late
    assert subscriber.plan == "pro" and active.count() == 30
    billing.handle_payment(db, "tr_new", m)
    assert (subscriber.plan, subscriber.next_plan) == ("basic", None)
    assert active.count() == 25 and db.query(ProductWatchlist).count() == 30   # switched off, not deleted


def test_switching_is_refused_with_too_many_logins_or_a_failed_payment(db, subscriber):
    db.add_all([User(workspace_id=3, username=f"u{i}", password_hash="x") for i in range(2)])
    db.commit()
    with pytest.raises(billing.BillingError, match="Verwijder eerst"):
        billing.switch_plan(db, subscriber, "basic")
    subscriber.status = "past_due"
    with pytest.raises(billing.BillingError, match="Overstappen kan nu niet"):
        billing.switch_plan(db, subscriber, "max")


def test_only_the_owner_of_a_paying_account_switches(client, owner, two_shops, monkeypatch):  # noqa: F811
    a, _ = two_shops
    assert a.post("/api/billing/switch", json={"plan": "max"}).status_code == 409   # billing is off
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    assert a.post("/api/billing/switch", json={"plan": "max"}).status_code == 409   # still on trial
    assert a.get("/api/billing").json()["upgrade_cents"] is None
    a.post("/api/team/users", json={"username": "hulp", "password": PASSWORD})
    helper = TestClient(app)
    assert helper.post("/api/auth/login", json={"username": "hulp", "password": PASSWORD}).status_code == 200
    assert helper.post("/api/billing/switch", json={"plan": "max"}).status_code == 403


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
