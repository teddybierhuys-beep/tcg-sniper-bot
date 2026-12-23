import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.adapters.base import AdapterError
from app.adapters.structured_data import parse_product_jsonld
from app.models import (
    ConnectionStatus, MonitoringMethod, Notification, PriceHistory, Product, ProductIdentifier, ProductWatchlist,
    ScannerLog, Shop, StockSnapshot, StockStatus,
)
from app.scanners.http import PoliteClient
from app.scanners.runner import scan_due_shops, scan_shop, scanner_state


def page(availability="InStock", price="54.99", gtin="0820650853470", extra=""):
    data = {"@context": "https://schema.org", "@type": "Product", "name": "Test ETB", "gtin13": gtin,
            "offers": {"@type": "Offer", "price": price, "priceCurrency": "EUR",
                       "availability": f"https://schema.org/{availability}"}}
    return f"<html><head><script type='application/ld+json'>{json.dumps(data)}</script></head><body>{extra}</body></html>"


class FakeShop:
    """Simulated retailer website (no real network)."""

    def __init__(self):
        self.robots = "User-agent: *\nDisallow: /checkout\n"
        self.pages: dict[str, tuple[int, str]] = {}
        self.requests: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=self.robots)
        status, body = self.pages.get(request.url.path, (404, "not found"))
        return httpx.Response(status, text=body)


@pytest.fixture
def fake():
    return FakeShop()


@pytest.fixture
def http(fake):
    c = PoliteClient(transport=httpx.MockTransport(fake.handler), sleep=lambda s: None)
    yield c
    c.close()


@pytest.fixture
def setup(db):
    shop = Shop(name="Fake Shop", website="https://fake.example", country="NL",
                monitoring_method=MonitoringMethod.public_page, adapter_key="structured_data",
                automation_permitted=True, terms_checked_at=datetime.now(timezone.utc), scan_interval_minutes=15)
    product = Product(name="Test ETB", language="EN", is_monitored=True)
    db.add_all([shop, product]); db.flush()
    db.add(ProductIdentifier(product_id=product.id, kind="gtin", value="00820650853470"))
    w = ProductWatchlist(product_id=product.id, shop_id=shop.id, product_url="https://fake.example/p/etb")
    db.add(w); db.commit()
    return shop, product, w


# ---------- parser ----------
def test_parse_jsonld_variants():
    obs = parse_product_jsonld(page())
    assert obs.stock_status == StockStatus.in_stock and obs.price_cents == 5499 and obs.gtin == "0820650853470"
    assert parse_product_jsonld(page("OutOfStock")).stock_status == StockStatus.out_of_stock
    assert parse_product_jsonld(page("PreOrder")).stock_status == StockStatus.preorder
    assert parse_product_jsonld(page(price="1.234,50")).price_cents == 123450
    graph = {"@graph": [{"@type": "WebPage"}, {"@type": "Product", "name": "X",
                                                "offers": [{"@type": "Offer", "price": 10, "availability": "InStock"}]}]}
    obs = parse_product_jsonld(f"<script type=\"application/ld+json\">{json.dumps(graph)}</script>")
    assert obs.price_cents == 1000 and obs.stock_status == StockStatus.in_stock
    with pytest.raises(AdapterError):
        parse_product_jsonld("<html>no data</html>")


# ---------- eligibility ----------
def test_manual_and_unconfirmed_shops_are_never_scanned(db, setup, http, fake):
    shop, _, _ = setup
    shop.automation_permitted = False
    db.commit()
    assert scanner_state(shop)[0] == "unsupported"
    assert scan_shop(db, shop, http).skipped_reason
    shop.automation_permitted, shop.monitoring_method = True, MonitoringMethod.manual
    db.commit()
    assert scan_shop(db, shop, http).skipped_reason
    assert fake.requests == []  # not a single request was made


# ---------- happy path + change detection ----------
def test_scan_records_snapshot_price_and_events(db, setup, http, fake):
    shop, product, w = setup
    fake.pages["/p/etb"] = (200, page("OutOfStock", "59.99"))
    s1 = scan_shop(db, shop, http)
    assert (s1.succeeded, s1.events) == (1, 0)
    assert shop.connection_status == ConnectionStatus.active and shop.last_successful_scan_at
    assert scanner_state(shop)[0] == "waiting"

    fake.pages["/p/etb"] = (200, page("InStock", "54.99"))
    s2 = scan_shop(db, shop, http)
    assert s2.events == 2  # restock + price drop
    cats = sorted(n.category for n in db.query(Notification))
    assert cats == ["price_drop", "restock"]
    assert db.query(StockSnapshot).count() == 2
    assert [p.price_cents for p in db.query(PriceHistory).order_by(PriceHistory.observed_at)] == [5999, 5499]

    # unchanged page: snapshot recorded, no new price row, no new events
    s3 = scan_shop(db, shop, http)
    assert s3.events == 0 and db.query(PriceHistory).count() == 2 and db.query(Notification).count() == 2
    assert db.query(StockSnapshot).count() == 3


def test_first_scan_in_stock_is_new_listing(db, setup, http, fake):
    shop, _, _ = setup
    fake.pages["/p/etb"] = (200, page())
    scan_shop(db, shop, http)
    assert [n.category for n in db.query(Notification)] == ["new_listing"]
    scan_shop(db, shop, http)
    assert db.query(Notification).count() == 1  # never duplicated


# ---------- safety ----------
def test_robots_disallowed_page_is_never_requested(db, setup, http, fake):
    shop, _, _ = setup
    fake.robots = "User-agent: *\nDisallow: /p/\n"
    fake.pages["/p/etb"] = (200, page())
    s = scan_shop(db, shop, http)
    assert (s.succeeded, s.failed) == (0, 1)
    assert "/p/etb" not in fake.requests
    assert "robots.txt" in shop.last_error


def test_robots_disallowing_the_whole_shop_stops_it(db, setup, http, fake):
    shop, _, _ = setup
    fake.robots = "User-agent: *\nDisallow: /\n"
    s = scan_shop(db, shop, http)
    assert s.blocked and shop.connection_status == ConnectionStatus.error
    assert fake.requests == ["/robots.txt"]


@pytest.mark.parametrize("status,body", [(429, "slow down"), (403, "denied"), (200, "<div class='g-recaptcha'>captcha</div>")])
def test_blocking_responses_are_not_worked_around(db, setup, http, fake, status, body):
    shop, product, _ = setup
    other = ProductWatchlist(product_id=db.query(Product).filter_by(name="Test ETB").one().id, shop_id=shop.id,
                             product_url="https://fake.example/p/other")
    # second product on same shop to prove we stop after the first block
    p2 = Product(name="Other", language="EN", is_monitored=True)
    db.add(p2); db.flush()
    other.product_id = p2.id
    db.add(other); db.commit()
    fake.pages["/p/etb"] = (status, body)
    fake.pages["/p/other"] = (status, body)
    s = scan_shop(db, shop, http)
    assert s.blocked and s.checked == 1
    assert shop.connection_status == ConnectionStatus.error
    assert fake.requests.count("/p/etb") + fake.requests.count("/p/other") == 1  # one request, no retries
    # an errored shop is skipped by the scheduler until the user resumes it
    assert scan_due_shops(db, http, now=datetime.now(timezone.utc) + timedelta(days=2)) == []


def test_server_errors_retry_with_backoff(db, setup, fake):
    sleeps, t = [], [0.0]
    c = PoliteClient(transport=httpx.MockTransport(fake.handler),
                     sleep=lambda x: (sleeps.append(x), t.__setitem__(0, t[0] + x)), clock=lambda: t[0])
    shop, _, _ = setup
    fake.pages["/p/etb"] = (503, "busy")
    s = scan_shop(db, shop, c)
    assert s.failed == 1 and fake.requests.count("/p/etb") == 3  # 1 try + 2 retries
    i = sleeps.index(5.0)  # first retry waits 5 s, the next one 10 s (exponential backoff)
    assert 10.0 in sleeps[i + 1:]
    assert shop.consecutive_failures == 1 and shop.connection_status != ConnectionStatus.error
    assert shop.next_scan_at is not None
    c.close()


def test_repeated_failures_back_off_then_error(db, setup, http, fake):
    shop, _, _ = setup
    fake.pages["/p/etb"] = (404, "gone")
    for _ in range(3):
        scan_shop(db, shop, http)
    assert shop.consecutive_failures == 3 and shop.connection_status == ConnectionStatus.error
    assert db.query(ScannerLog).filter_by(result="error").count() == 3


def test_wrong_product_on_page_is_not_recorded(db, setup, http, fake):
    shop, _, _ = setup
    fake.pages["/p/etb"] = (200, page(gtin="4006381333931"))
    s = scan_shop(db, shop, http)
    assert s.failed == 1 and db.query(StockSnapshot).count() == 0
    assert "een andere dan" in db.query(ScannerLog).one().message


def test_one_shop_failing_does_not_stop_others(db, setup, http, fake):
    shop, product, _ = setup
    shop2 = Shop(name="Broken", website="https://fake.example", country="NL", monitoring_method=MonitoringMethod.public_page,
                 adapter_key="structured_data", automation_permitted=True, terms_checked_at=datetime.now(timezone.utc))
    db.add(shop2); db.flush()
    db.add(ProductWatchlist(product_id=product.id, shop_id=shop2.id, product_url="https://fake.example/p/missing"))
    db.commit()
    fake.pages["/p/etb"] = (200, page())
    results = {r.shop_id: r for r in scan_due_shops(db, http)}
    assert results[shop.id].succeeded == 1 and results[shop2.id].failed == 1


def test_polite_delay_between_requests_same_host(fake):
    sleeps, t = [], [0.0]
    c = PoliteClient(transport=httpx.MockTransport(fake.handler), sleep=lambda s: (sleeps.append(s), t.__setitem__(0, t[0] + s)),
                     clock=lambda: t[0])
    fake.pages["/a"] = (200, page())
    c.get("https://fake.example/a")
    c.get("https://fake.example/a")
    assert sleeps and all(s <= 10 for s in sleeps) and sum(sleeps) >= 10
    c.close()


# ---------- API ----------
def test_scanner_api_requires_terms_and_min_interval(auth_client):
    shop = auth_client.post("/api/shops", json={"name": "S", "website": "https://s.example", "country": "NL"}).json()
    r = auth_client.put(f"/api/scanner/shops/{shop['id']}", json={"adapter_key": "structured_data", "automation_permitted": True})
    assert r.status_code == 422 and "voorwaarden" in r.json()["detail"]
    auth_client.put(f"/api/shops/{shop['id']}", json={**{k: shop[k] for k in ("name", "website", "country", "monitoring_method",
                    "connection_status")}, "terms_checked_at": "2026-12-01T00:00:00Z"})
    assert auth_client.put(f"/api/scanner/shops/{shop['id']}", json={"adapter_key": "structured_data",
                           "automation_permitted": True, "scan_interval_minutes": 1}).status_code == 422
    r = auth_client.put(f"/api/scanner/shops/{shop['id']}", json={"adapter_key": "structured_data",
                        "automation_permitted": True, "scan_interval_minutes": 15})
    assert r.status_code == 200 and r.json()["state"] == "active"
    assert auth_client.post(f"/api/scanner/shops/{shop['id']}/pause").json()["state"] == "paused"
    assert auth_client.post(f"/api/scanner/shops/{shop['id']}/scan").status_code == 409
    assert auth_client.post(f"/api/scanner/shops/{shop['id']}/resume").json()["state"] == "active"


def test_unsupported_shop_cannot_enable_automation(auth_client):
    auth_client.post("/api/shops/known")
    pc = next(s for s in auth_client.get("/api/shops").json() if s["name"] == "Pokémon Center")
    auth_client.put(f"/api/shops/{pc['id']}", json={**{k: pc[k] for k in ("name", "website", "country", "monitoring_method",
                    "connection_status")}, "terms_checked_at": "2026-12-01T00:00:00Z"})
    r = auth_client.put(f"/api/scanner/shops/{pc['id']}", json={"adapter_key": "structured_data", "automation_permitted": True})
    assert r.status_code == 422


def test_stock_and_status_endpoints(auth_client):
    shop = auth_client.post("/api/shops", json={"name": "S", "website": "https://s.example", "country": "NL"}).json()
    p = auth_client.post("/api/products", json={"name": "ETB", "language": "EN", "is_monitored": True}).json()
    w = auth_client.post(f"/api/products/{p['id']}/watchlists", json={"shop_id": shop["id"], "product_url": "https://s.example/etb"}).json()
    auth_client.post(f"/api/watchlists/{w['id']}/manual-check", json={"stock_status": "out_of_stock", "price_cents": 5999})
    auth_client.post(f"/api/watchlists/{w['id']}/manual-check", json={"stock_status": "in_stock", "price_cents": 5499})
    [row] = auth_client.get("/api/stock").json()
    assert row["stock_status"] == "in_stock" and row["previous_status"] == "out_of_stock"
    assert row["scanner_state"] == "unsupported" and row["observations"] == 2
    status = auth_client.get("/api/scanner/status").json()
    assert status["adapters"][0]["key"] == "structured_data"
    assert status["shops"][0]["targets"] == 1
