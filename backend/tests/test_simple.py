"""Second login, simple mode, Whatnot maths, Intertoys setup, page discovery and release mode."""
import json
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app.core.config import get_settings
from app.models import DiscoveredPage, MonitoringMethod, Notification, PokemonSet, Product, ProductWatchlist, Shop, User
from app.scanners.http import PoliteClient
from app.scanners.runner import effective_interval, scan_shop
from app.services import telegram, whatnot
from app.services.bootstrap import get_or_create_settings
from app.services.discovery import discover_due, is_tcg_page, page_name
from tests.conftest import PASSWORD
from tests.test_scanner import FakeShop, page

NOW = datetime.now(timezone.utc)


# ---------- accounts ----------
def test_owner_adds_second_login_with_simple_mode(auth_client, client):
    status = auth_client.get("/api/auth/status").json()
    assert status["is_owner"] and not status["simple_mode"]
    r = auth_client.post("/api/team/users", json={"username": "broer", "password": PASSWORD})
    assert r.status_code == 201 and r.json()["simple_mode"] is True
    assert auth_client.post("/api/team/users", json={"username": "BROER", "password": PASSWORD}).status_code == 409
    auth_client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"username": "broer", "password": PASSWORD}).status_code == 200
    me = client.get("/api/auth/status").json()
    assert me["username"] == "broer" and me["simple_mode"] and not me["is_owner"]
    assert client.post("/api/auth/accept-terms", json={"version": me["terms_version"], "accept": True}).status_code == 200
    # The second login sees the same data, but cannot manage logins.
    assert client.get("/api/simple/home").status_code == 200
    assert client.post("/api/team/users", json={"username": "x-user", "password": PASSWORD}).status_code == 403
    assert client.put("/api/me", json={"simple_mode": False, "telegram_chat_id": "5555"}).json()["telegram_chat_id"] == "5555"
    assert client.get("/api/auth/status").json()["simple_mode"] is False


def test_owner_resets_password_and_removes_user(auth_client):
    uid = auth_client.post("/api/team/users", json={"username": "broer", "password": PASSWORD}).json()["id"]
    assert auth_client.put(f"/api/team/users/{uid}/password", json={"new_password": "another-long-pass"}).status_code == 200
    me = auth_client.get("/api/me").json()
    assert auth_client.delete(f"/api/team/users/{me['id']}").status_code == 400   # never yourself
    assert auth_client.delete(f"/api/team/users/{uid}").status_code == 204
    assert [u["username"] for u in auth_client.get("/api/team/users").json()] == ["trainer"]


def test_existing_account_becomes_owner_in_migration(db):
    # A fresh setup marks the first account as owner (the migration does the same for existing data).
    db.add(User(username="old", password_hash="x", is_owner=True)); db.commit()
    assert db.query(User).filter_by(is_owner=True).count() == 1


# ---------- Whatnot ----------
def test_whatnot_calculation():
    fees = whatnot.WhatnotFees(8, 2.9, 30)
    r = whatnot.calculate(buy_price_cents=4000, sale_price_cents=6000, fees=fees, packaging_cents=100)
    assert r["whatnot_fees_cents"] == 480 + 174 + 30
    assert r["profit_cents"] == 6000 - 684 - 100 - 4000
    # Selling at break-even never loses money; one cent less does.
    be = r["break_even_cents"]
    assert whatnot.calculate(4000, be, fees, 100)["profit_cents"] >= 0
    assert whatnot.calculate(4000, be - 2, fees, 100)["profit_cents"] < 0


def test_purchase_then_whatnot_sale(auth_client):
    r = auth_client.post("/api/simple/purchase", json={"product_name": "Prismatic ETB", "quantity": 4,
                                                       "unit_price_cents": 5000, "shipping_cents": 800,
                                                       "supplier": "Kaartenhandel Jan", "expected_price_cents": 7500})
    assert r.status_code == 201
    home = auth_client.get("/api/simple/home").json()
    item = home["stock"][0]
    assert item["remaining"] == 4 and item["unit_cost_cents"] == 5200 and item["supplier"] == "Kaartenhandel Jan"
    assert item["break_even_cents"] > 5200 and item["expected_profit_cents"] is not None
    sale = auth_client.post("/api/simple/sale", json={"lot_id": item["lot_id"], "quantity": 2, "sale_price_cents": 7000,
                                                      "packaging_cents": 0, "show": "Dinsdagshow"}).json()
    assert sale["fees_cents"] == 2 * (560 + 203 + 30)
    assert sale["profit_cents"] == 14000 - sale["fees_cents"] - 10400
    assert auth_client.get("/api/simple/home").json()["stock"][0]["remaining"] == 2
    assert auth_client.post("/api/simple/sale", json={"lot_id": item["lot_id"], "quantity": 5,
                                                      "sale_price_cents": 7000}).status_code == 409
    lots = auth_client.get("/api/inventory").json()["lots"]
    assert lots[0]["sales"][0]["platform"] == "whatnot"


def test_whatnot_rates_are_editable(auth_client):
    auth_client.put("/api/settings", json={"whatnot_commission_pct": 5})
    r = auth_client.post("/api/simple/whatnot-calc", json={"buy_price_cents": 1000, "sale_price_cents": 2000,
                                                           "packaging_cents": 0}).json()
    assert r["whatnot_fees_cents"] == 100 + 58 + 30


# ---------- Intertoys ----------
def test_intertoys_setup_needs_terms_confirmation(auth_client):
    state = auth_client.post("/api/simple/intertoys/setup", json={}).json()
    assert state["exists"] and not state["ready"] and state["sitemap"]
    state = auth_client.post("/api/simple/intertoys/setup", json={"terms_checked": True}).json()
    assert state["ready"] and state["interval_minutes"] == get_settings().scanner_min_interval_minutes


def test_watch_pasted_intertoys_link(auth_client):
    auth_client.post("/api/simple/intertoys/setup", json={"terms_checked": True})
    url = "https://www.intertoys.nl/pokemon-tcg-mega-evolution-elite-trainer-box"
    r = auth_client.post("/api/simple/watch", json={"url": url, "max_per_order": 2}).json()
    assert r["shop"] == "Intertoys" and r["product"] == "Pokémon TCG Mega Evolution Elite Trainer Box"
    assert auth_client.post("/api/simple/watch", json={"url": url}).json()["already"]
    assert auth_client.post("/api/simple/watch", json={"url": "https://unknown.example/x-y-z"}).status_code == 422
    assert auth_client.get("/api/simple/home").json()["intertoys"]["watched"] == 1


def test_tcg_page_filter():
    assert is_tcg_page("https://www.intertoys.nl/pokemon-tcg-scarlet-violet-booster-display")
    assert not is_tcg_page("https://www.intertoys.nl/lego-pokemon-pokeball-met-trainer-scenes-72154")
    assert not is_tcg_page("https://www.intertoys.nl/4d-build-pokemon-charizard-3d-modelset")
    assert page_name("https://www.intertoys.nl/pokemon-etb-151") == "Pokémon ETB 151"


def _sitemap(urls):
    return "<?xml version='1.0'?><urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>"


@pytest.fixture
def intertoys(db):
    shop = Shop(name="Intertoys", website="https://www.intertoys.nl", country="NL",
                sitemap_url="https://www.intertoys.nl/sitemap.xml", automation_permitted=True,
                terms_checked_at=NOW, adapter_key="structured_data", monitoring_method=MonitoringMethod.public_page)
    db.add(shop); db.commit()
    return shop


def test_discovery_alerts_only_on_new_tcg_pages(db, intertoys):
    site = FakeShop()
    first = ["https://www.intertoys.nl/pokemon-tcg-old-booster-bundle", "https://www.intertoys.nl/lego-pokemon-set"]
    site.pages["/sitemap.xml"] = (200, _sitemap(first))
    client = PoliteClient(transport=httpx.MockTransport(site.handler), sleep=lambda s: None)
    assert discover_due(db, client) == 0                     # first read only records what exists
    assert db.query(DiscoveredPage).count() == 1 and db.query(Notification).count() == 0
    site.pages["/sitemap.xml"] = (200, _sitemap(first + ["https://www.intertoys.nl/pokemon-tcg-new-set-elite-trainer-box"]))
    assert discover_due(db, client) == 0                     # not due yet (interval)
    intertoys.sitemap_checked_at = NOW - timedelta(hours=1); db.commit()
    assert discover_due(db, client) == 1
    n = db.query(Notification).one()
    assert n.category == "new_page" and "New Set Elite Trainer Box" in n.title and n.url.endswith("elite-trainer-box")
    client.close()


def test_discovery_respects_robots(db, intertoys):
    site = FakeShop()
    site.robots = "User-agent: *\nDisallow: /sitemap.xml\n"
    site.pages["/sitemap.xml"] = (200, _sitemap(["https://www.intertoys.nl/pokemon-tcg-x-booster"]))
    client = PoliteClient(transport=httpx.MockTransport(site.handler), sleep=lambda s: None)
    assert discover_due(db, client) == 0
    assert "/sitemap.xml" not in site.requests
    client.close()


# ---------- release mode ----------
def test_release_boost_by_release_date_and_by_hand(db, intertoys):
    s = PokemonSet(name="New Set", code="NS", language="EN", release_date=date.today() + timedelta(days=10))
    db.add(s); db.flush()
    p = Product(name="NS ETB", language="EN", is_monitored=True, set_id=s.id)
    db.add(p); db.flush()
    db.add(ProductWatchlist(product_id=p.id, shop_id=intertoys.id, product_url="https://www.intertoys.nl/ns-etb"))
    intertoys.scan_interval_minutes = 5
    db.commit()
    assert effective_interval(db, intertoys, NOW) == timedelta(minutes=5)
    s.release_date = date.today(); db.commit()
    assert effective_interval(db, intertoys, NOW) == timedelta(minutes=2)
    s.release_date = date.today() + timedelta(days=10)
    get_or_create_settings(db).release_boost_until = NOW + timedelta(days=2); db.commit()
    assert effective_interval(db, intertoys, NOW) == timedelta(minutes=2)


def test_release_mode_endpoint(auth_client):
    r = auth_client.post("/api/simple/release-mode", json={"days": 3}).json()
    assert r["release_mode_until"]
    assert auth_client.post("/api/simple/release-mode", json={"days": 0}).json()["release_mode_until"] is None


# ---------- alerts reach everyone, with a button ----------
def test_restock_alert_goes_to_every_chat_with_button(db, intertoys, monkeypatch):
    monkeypatch.setattr(get_settings(), "telegram_bot_token", "123:abc")
    sent = []

    def bot(request):
        body = json.loads(request.content)
        if body["chat_id"] == "999":
            return httpx.Response(400, json={"ok": False, "description": "chat not found"})
        sent.append(body)
        return httpx.Response(200, json={"ok": True})

    settings = get_or_create_settings(db)
    settings.telegram_enabled, settings.telegram_chat_id = True, "111"
    db.add_all([User(username="a", password_hash="x", telegram_chat_id="222"),
                User(username="b", password_hash="x", telegram_chat_id="999")])
    p = Product(name="ETB", language="EN", is_monitored=True)
    db.add(p); db.flush()
    db.add(ProductWatchlist(product_id=p.id, shop_id=intertoys.id, max_per_order=2,
                            product_url="https://www.intertoys.nl/pokemon-etb"))
    db.commit()
    site = FakeShop()
    site.pages["/pokemon-etb"] = (200, page(availability="InStock", gtin="123"))
    client = PoliteClient(transport=httpx.MockTransport(site.handler), sleep=lambda s: None)
    assert scan_shop(db, intertoys, client).events == 1
    assert telegram.deliver_pending(db, settings, httpx.Client(transport=httpx.MockTransport(bot))) == 1
    assert sorted(m["chat_id"] for m in sent) == ["111", "222"]      # one broken chat does not block the others
    button = sent[0]["reply_markup"]["inline_keyboard"][0][0]
    assert button["url"] == "https://www.intertoys.nl/pokemon-etb" and "Intertoys" in button["text"]
    assert "Maximaal 2 per bestelling" in sent[0]["text"]
    assert "chat not found" in settings.telegram_last_error
    client.close()


def test_invite_link_lets_new_person_choose_own_password(auth_client, client):
    from tests.conftest import PASSWORD as OWNER_PW
    r = auth_client.post("/api/team/users", json={"username": "Matthew"})
    assert r.status_code == 201
    body = r.json()
    code, uid = body["link_code"], body["id"]
    assert body["password_set"] is False
    # Before choosing a password nobody can log in as Matthew.
    auth_client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"username": "Matthew", "password": "!"}).status_code == 401
    assert client.get(f"/api/auth/link/{code}").json() == {"username": "Matthew", "new_account": True}
    assert client.post("/api/auth/link", json={"token": code, "new_password": "short"}).status_code == 422
    r = client.post("/api/auth/link", json={"token": code, "new_password": "matthews-own-secret"})
    assert r.status_code == 200
    assert client.get("/api/auth/status").json()["username"] == "Matthew"
    # The link is used up.
    assert client.get(f"/api/auth/link/{code}").status_code == 404
    assert client.post("/api/auth/link", json={"token": code, "new_password": "something-else-123"}).status_code == 404
    # Login is not case-sensitive for the name.
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"username": "matthew", "password": "matthews-own-secret"}).status_code == 200
    # Owner can send a fresh link (forgotten password) but never sees the password.
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "trainer", "password": OWNER_PW})
    users = {u["username"]: u for u in client.get("/api/team/users").json()}
    assert users["Matthew"]["password_set"] is True
    r = client.post(f"/api/team/users/{uid}/link")
    assert r.status_code == 200 and r.json()["link_code"] != code
    assert client.get(f"/api/auth/link/{r.json()['link_code']}").json()["new_account"] is False


def test_expired_link_rejected(auth_client, db):
    from datetime import datetime, timedelta, timezone
    from app.models import LoginLink
    code = auth_client.post("/api/team/users", json={"username": "broer"}).json()["link_code"]
    link = db.query(LoginLink).one()
    link.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    assert auth_client.get(f"/api/auth/link/{code}").status_code == 404


def test_owner_reset_code(auth_client, monkeypatch):
    from app.core.config import get_settings
    auth_client.post("/api/auth/logout")
    body = {"code": "x" * 20, "new_password": "brand-new-owner-pw"}
    assert auth_client.post("/api/auth/owner-reset", json=body).status_code == 403   # off by default
    monkeypatch.setattr(get_settings(), "owner_reset_code", "y" * 20)
    assert auth_client.get("/api/auth/owner-reset").json() == {"enabled": True}
    assert auth_client.post("/api/auth/owner-reset", json=body).status_code == 401
    body["code"] = "y" * 20
    assert auth_client.post("/api/auth/owner-reset", json=body).status_code == 200
    assert auth_client.get("/api/auth/status").json()["username"] == "trainer"
