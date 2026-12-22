"""Correcting stock and sales, single alerts, and the faster lists."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import event

from app.models import Notification, Product, ProductWatchlist, Shop, StockSnapshot, StockStatus


def _product(db, name="Doos"):
    p = Product(name=name, language="EN")
    db.add(p)
    db.commit()
    return p


def _lot(client, p, **kw):
    r = client.post("/api/inventory/lots", json={"product_id": p.id, "quantity": 3, "unit_price_cents": 1000, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _sale(client, lot, **kw):
    r = client.post(f"/api/inventory/lots/{lot['id']}/sales",
                    json={"quantity": 1, "sale_price_cents": 2000, "platform": "ebay", **kw})
    assert r.status_code == 201, r.text
    return r.json()["sales"][-1]


def test_correct_a_stock_line(auth_client, db):
    lot = _lot(auth_client, _product(db))
    r = auth_client.patch(f"/api/inventory/lots/{lot['id']}", json={
        "location": "Kast A", "quantity": 5, "unit_price_cents": 900, "shipping_cents": 500}).json()
    assert (r["location"], r["quantity"], r["total_cents"], r["unit_cost_cents"]) == ("Kast A", 5, 5000, 1000)
    # Without amounts only the place and the note change.
    r = auth_client.patch(f"/api/inventory/lots/{lot['id']}", json={"location": "Kast B"}).json()
    assert (r["location"], r["total_cents"]) == ("Kast B", 5000)


def test_stock_line_cannot_go_below_what_was_sold(auth_client, db):
    lot = _lot(auth_client, _product(db))
    _sale(auth_client, lot, quantity=2)
    r = auth_client.patch(f"/api/inventory/lots/{lot['id']}", json={"quantity": 1})
    assert r.status_code == 409 and "al 2 van verkocht" in r.json()["detail"]


def test_correct_a_sale_keeps_the_date(auth_client, db):
    lot = _lot(auth_client, _product(db))
    sale = _sale(auth_client, lot, sold_at="2026-01-05T12:00:00Z")
    body = {"quantity": 3, "sale_price_cents": 2500, "platform": "vinted", "fees_cents": 100}
    r = auth_client.put(f"/api/sales/{sale['id']}", json=body)
    assert r.status_code == 200, r.text
    new = r.json()["sales"][0]
    assert (new["quantity"], new["platform"], new["profit_cents"]) == (3, "vinted", 7500 - 100 - 3000)
    assert new["sold_at"].startswith("2026-01-05T12:00")
    assert auth_client.put(f"/api/sales/{sale['id']}", json={**body, "quantity": 4}).status_code == 409


def test_read_one_alert(auth_client, db):
    for category in ("restock", "price_drop", "release"):
        db.add(Notification(category=category, title=category, dedupe_key=category))
    db.commit()
    assert auth_client.get("/api/notifications/unread-count").json() == {"unread": 2}
    [first] = auth_client.get("/api/notifications?category=restock").json()
    assert auth_client.post(f"/api/notifications/{first['id']}/read").status_code == 204
    assert auth_client.get("/api/notifications/unread-count").json() == {"unread": 1}
    assert {n["category"] for n in auth_client.get("/api/notifications?unread=true").json()} == {"price_drop", "release"}
    assert auth_client.post("/api/notifications/99999/read").status_code == 404


def test_stock_list_shows_last_two_checks_with_few_queries(auth_client, db):
    now = datetime.now(timezone.utc)
    shop = Shop(name="Winkel", website="https://winkel.example", country="NL")
    db.add(shop)
    db.flush()
    for i in range(6):
        p = _product(db, f"Doos {i}")
        db.add(ProductWatchlist(product_id=p.id, shop_id=shop.id))
        for hours, status, cents in ((3, StockStatus.unknown, 1), (2, StockStatus.out_of_stock, 5000), (1, StockStatus.in_stock, 4500)):
            db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, stock_status=status, price_cents=cents,
                                 observed_at=now - timedelta(hours=hours), source="manual"))
    db.commit()
    queries = []
    listen = lambda *a: queries.append(a[2])  # noqa: E731
    event.listen(db.get_bind(), "before_cursor_execute", listen)
    try:
        rows = auth_client.get("/api/stock").json()
    finally:
        event.remove(db.get_bind(), "before_cursor_execute", listen)
    assert len(rows) == 6
    assert all((r["stock_status"], r["previous_status"], r["price_cents"], r["previous_price_cents"], r["observations"])
               == ("in_stock", "out_of_stock", 4500, 5000, 3) for r in rows)
    assert len(queries) < 12


def test_overview_shows_profit_of_this_month(auth_client, db):
    lot = _lot(auth_client, _product(db))
    _sale(auth_client, lot)
    _sale(auth_client, lot, sold_at="2025-01-05T12:00:00Z")
    counts = auth_client.get("/api/overview").json()["counts"]
    assert (counts["profit_month_cents"], counts["revenue_month_cents"]) == (1000, 2000)
