"""Whatnot connection: token handling, listings, orders booked into stock, cancellations, linking."""
import logging
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core.logging import redact
from app.core.security import decrypt_secret
from app.models import SaleRecord, WhatnotConnection, WhatnotItemState, WhatnotListing, WhatnotOrderItem
from app.services import whatnot_sync as ws

TOKEN = "wn_pat_tk_testtoken1234"
NOW = datetime.now(timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


class FakeWhatnot:
    """A tiny stand-in for the Seller API, with two pages of orders to exercise the cursor."""

    def __init__(self):
        self.products = [{"id": "11", "title": "Prismatic Evolutions ETB", "url": "https://www.whatnot.com/x/11",
                          "cost_per_item": {"amount": "45.00", "currency": "EUR"}}]
        self.variants = {"11": [{"id": "111", "sku": "PE-ETB", "selected_options": [],
                                 "price": {"amount": "69.00", "currency": "EUR"}, "inventory": {"available_quantity": 4}}]}
        self.orders = []
        self.items = {}
        self.calls = []
        self.forbidden = set()

    def add_order(self, oid, status, title, price, qty=1, product_id="11", days_ago=1, currency="EUR"):
        self.orders.insert(0, {"id": oid, "status": status, "created_at": _iso(NOW - timedelta(days=days_ago)),
                               "transaction_type": "auction", "url": f"https://www.whatnot.com/dashboard/orders/{oid}"})
        self.items[oid] = [{"id": f"{oid}1", "order_id": oid, "product_id": product_id, "quantity": qty,
                            "unit_price": {"amount": price, "currency": currency},
                            "purchased_item": {"title": title, "sku": None, "description": None}}]

    def set_status(self, oid, status):
        next(o for o in self.orders if o["id"] == oid)["status"] = status

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {TOKEN}"
        path = request.url.path.removeprefix("/seller-api/rest/v2")
        self.calls.append(path)
        if path in self.forbidden:
            return httpx.Response(403, json={"detail": "forbidden"})
        cursor = request.url.params.get("cursor")
        if path == "/orders":
            # page size 1 here, so the cursor is used
            orders = sorted(self.orders, key=lambda o: o["created_at"], reverse=True)   # newest first
            i = int(cursor or 0)
            nxt = str(i + 1) if i + 1 < len(self.orders) else None
            return httpx.Response(200, json={"data": orders[i:i + 1], "next_cursor": nxt})
        if path == "/products":
            return httpx.Response(200, json={"data": self.products, "next_cursor": None})
        if path.startswith("/products/") and path.endswith("/variants"):
            return httpx.Response(200, json={"data": self.variants[path.split("/")[2]], "next_cursor": None})
        if path.startswith("/orders/") and path.endswith("/items"):
            return httpx.Response(200, json={"data": self.items[path.split("/")[2]], "next_cursor": None})
        return httpx.Response(404)

    def client(self, token=TOKEN):
        return ws.WhatnotClient(token, transport=httpx.MockTransport(self.handler),
                                base_url="https://api.whatnot.com/seller-api/rest/v2", pause_seconds=0)


@pytest.fixture
def fake(monkeypatch):
    f = FakeWhatnot()
    monkeypatch.setattr(ws, "make_client", lambda token: f.client(token))
    return f


def _stock(client, name="Prismatic Evolutions ETB", qty=3):
    r = client.post("/api/simple/purchase", json={"product_name": name, "quantity": qty, "unit_price_cents": 4500})
    assert r.status_code == 201
    return r.json()


def test_connect_stores_token_encrypted_and_never_returns_it(auth_client, fake, db):
    assert auth_client.post("/api/whatnot/connect", json={"token": "not-a-whatnot-token"}).status_code == 422
    r = auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    assert r.status_code == 200 and r.json()["token_hint"] == "1234"
    conn = db.query(WhatnotConnection).one()
    assert TOKEN not in conn.token_encrypted and decrypt_secret(conn.token_encrypted) == TOKEN
    body = auth_client.get("/api/whatnot").text
    assert TOKEN not in body
    # The first sync ran in the background after connecting: listings are there.
    data = auth_client.get("/api/whatnot").json()
    assert data["connected"] and data["last_sync_at"] and data["listed_units"] == 4
    assert data["listings"][0]["cost_cents"] == 4500 and data["listings"][0]["price_cents"] == 6900


def test_connect_explains_missing_scope(auth_client, fake):
    fake.forbidden.add("/orders")
    r = auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    assert r.status_code == 400 and "read:orders" in r.json()["detail"]


def test_orders_are_booked_into_stock_with_fees(auth_client, fake, db):
    _stock(auth_client)
    fake.add_order("900", "completed", "Prismatic Evolutions ETB", "70.00")
    fake.add_order("901", "pending", "Prismatic Evolutions ETB", "68.00")
    fake.add_order("902", "completed", "Losse Charizard kaart", "25.00", product_id="99")
    fake.add_order("903", "completed", "Old order", "10.00", days_ago=200)   # before the first-sync window
    auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    sales = db.query(SaleRecord).all()
    assert len(sales) == 1
    s = sales[0]
    assert s.platform == "whatnot" and s.sale_price_cents == 7000 and s.whatnot_item_id == "9001"
    assert s.fees_cents == round(7000 * 0.109 + 30)   # 8% + 2.9% + €0.30
    states = {i.whatnot_order_id: i.state for i in db.query(WhatnotOrderItem).all()}
    assert states == {"900": WhatnotItemState.booked, "901": WhatnotItemState.waiting,
                      "902": WhatnotItemState.needs_link}
    data = auth_client.get("/api/whatnot").json()
    assert [i["title"] for i in data["open_items"]] == ["Losse Charizard kaart"]


def test_link_books_waiting_sale_and_is_remembered(auth_client, fake, db):
    fake.add_order("902", "completed", "Losse Charizard kaart", "25.00", product_id="99")
    auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    item = auth_client.get("/api/whatnot").json()["open_items"][0]
    r = auth_client.post("/api/whatnot/link", json={"link_key": item["link_key"], "product_name": "Charizard single"})
    assert r.json()["booked"] == 0 and r.json()["no_stock"] == 1   # linked, but nothing in stock yet
    _stock(auth_client, name="Charizard single", qty=2)            # entering the purchase books the waiting sale
    assert db.query(SaleRecord).count() == 1
    # A later sale of the same Whatnot product is booked straight away.
    fake.add_order("904", "completed", "Losse Charizard kaart", "27.00", product_id="99")
    assert ws.run_sync(db)["new_sales"] == 1
    assert db.query(SaleRecord).count() == 2


def test_cancellation_removes_booked_sale(auth_client, fake, db):
    _stock(auth_client)
    fake.add_order("900", "pending_fulfillment", "Prismatic Evolutions ETB", "70.00")
    auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    assert db.query(SaleRecord).count() == 1
    fake.set_status("900", "cancelled")
    ws.run_sync(db)
    db.expire_all()
    assert db.query(SaleRecord).count() == 0
    assert db.query(WhatnotOrderItem).one().state == WhatnotItemState.cancelled


def test_unchanged_orders_are_not_read_again(auth_client, fake, db):
    _stock(auth_client)
    fake.add_order("900", "completed", "Prismatic Evolutions ETB", "70.00")
    auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    fake.calls.clear()
    ws.run_sync(db)
    assert "/orders/900/items" not in fake.calls
    assert db.query(SaleRecord).count() == 1   # never booked twice


def test_sale_spanning_two_purchases_and_other_currency(auth_client, fake, db):
    _stock(auth_client, qty=1)
    _stock(auth_client, qty=2)
    fake.add_order("905", "completed", "Prismatic Evolutions ETB", "60.00", qty=2)
    fake.add_order("906", "completed", "Prismatic Evolutions ETB", "60.00", currency="USD")
    auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    sales = db.query(SaleRecord).order_by(SaleRecord.lot_id).all()
    assert [s.quantity for s in sales] == [1, 1] and sales[0].lot_id != sales[1].lot_id
    assert db.query(WhatnotOrderItem).filter_by(whatnot_order_id="906").one().state == WhatnotItemState.other_currency


def test_bad_token_error_is_kept_and_shown(auth_client, fake, db, monkeypatch):
    auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    monkeypatch.setattr(ws, "make_client", lambda token: ws.WhatnotClient(
        token, transport=httpx.MockTransport(lambda r: httpx.Response(401)), pause_seconds=0))
    assert "sleutel" in ws.run_sync(db)["error"]
    assert "sleutel" in auth_client.get("/api/whatnot").json()["last_error"]
    assert auth_client.delete("/api/whatnot/connect").status_code == 204
    assert auth_client.get("/api/whatnot").json()["connected"] is False


def test_listings_removed_on_whatnot_disappear(auth_client, fake, db):
    auth_client.post("/api/whatnot/connect", json={"token": TOKEN})
    fake.products = []
    ws.run_sync(db)
    assert db.query(WhatnotListing).count() == 0


def test_token_is_redacted_from_logs():
    assert TOKEN not in redact(f"calling with {TOKEN}")
    assert "wn_pat_tk_***" in redact(f"calling with {TOKEN}")


def test_needs_login(client):
    assert client.get("/api/whatnot").status_code == 401
    assert client.post("/api/whatnot/connect", json={"token": TOKEN}).status_code == 401
