from datetime import date, datetime, timedelta, timezone

import pytest

from app.models import (
    MarketPriceKind, MarketSale, MatchConfidence, Product, ProductWatchlist, PurchaseHistory, Shop, ShopRestriction,
    StockSnapshot, StockStatus,
)
from app.services.bootstrap import get_or_create_settings


def _shop(db, name, **kw):
    s = Shop(name=name, website=f"https://{name.lower()}.example", country="NL", **kw)
    db.add(s); db.commit()
    return s


def _stock(db, product, shop, price, minutes_ago=5, status=StockStatus.in_stock, quantity=None):
    db.add(StockSnapshot(product_id=product.id, shop_id=shop.id, price_cents=price, stock_status=status, quantity=quantity,
                         observed_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago), source="manual",
                         product_url=f"{shop.website}/etb"))
    db.commit()


def _sales(db, product, prices):
    now = datetime.now(timezone.utc)
    for i, c in enumerate(prices):
        db.add(MarketSale(product_id=product.id, source="cardmarket", kind=MarketPriceKind.completed_sale, price_cents=c,
                          observed_at=now - timedelta(days=i), match_confidence=MatchConfidence.verified))
    db.commit()


@pytest.fixture
def setup(db):
    p = Product(name="Elite Trainer Box", language="EN", max_price_cents=6000)
    db.add(p); db.commit()
    a, b = _shop(db, "Alpha"), _shop(db, "Beta")
    _sales(db, p, [9000] * 12)
    return p, a, b


def _check(prep, key):
    return next(c for c in prep["checks"] if c["key"] == key)


def test_ready_for_review_when_all_checks_pass(auth_client, db, setup):
    p, a, _ = setup
    _stock(db, p, a, 5000)
    r = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id, "quantity": 2})
    assert r.status_code == 201
    d = r.json()
    assert d["status"] == "ready_for_review"
    assert d["unit_price_cents"] == 5000 and d["total_cents"] == 10000
    assert d["expected_profit_cents"] > 0
    assert d["product_url"] == "https://alpha.example/etb"
    assert all(not c["blocking"] for c in d["checks"])


def test_stale_stock_and_max_price_block(auth_client, db, setup):
    p, a, b = setup
    _stock(db, p, a, 5000, minutes_ago=180)
    d = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id}).json()
    assert d["status"] == "evaluating" and _check(d, "stock")["blocking"]
    _stock(db, p, b, 6500)
    d = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": b.id}).json()
    assert d["status"] == "evaluating" and _check(d, "max_price")["blocking"]


def test_limits_budget_and_no_resale(auth_client, db, setup):
    p, a, b = setup
    _stock(db, p, a, 5000)
    db.add(ProductWatchlist(product_id=p.id, shop_id=a.id, max_per_order=2)); db.commit()
    d = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id, "quantity": 3}).json()
    assert _check(d, "shop_limit")["blocking"]
    # fixing the quantity re-runs the checks
    d = auth_client.patch(f"/api/purchases/{d['id']}/quantity", json={"quantity": 2}).json()
    assert d["status"] == "ready_for_review"

    # budget: 10000 reserved by the first purchase, only 5000 left
    auth_client.put("/api/budget", json={"total_budget_cents": 15000, "max_purchase_cents": None})
    budget = auth_client.get("/api/budget").json()
    assert budget["reserved_cents"] == 10000 and budget["remaining_cents"] == 5000
    _stock(db, p, b, 5000)
    d2 = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": b.id, "quantity": 2}).json()
    assert _check(d2, "budget")["blocking"]
    auth_client.delete(f"/api/purchases/{d2['id']}")

    db.add(ShopRestriction(shop_id=b.id, kind="no_resale", description="Not for resale")); db.commit()
    d3 = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": b.id, "quantity": 1}).json()
    assert _check(d3, "no_resale")["blocking"] and d3["status"] == "evaluating"


def test_own_maximum_counts_bought_and_reserved(auth_client, db, setup):
    p, a, b = setup
    p.max_quantity = 3; db.commit()
    _stock(db, p, a, 5000); _stock(db, p, b, 5100)
    first = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id, "quantity": 2}).json()
    assert first["status"] == "ready_for_review"
    second = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": b.id, "quantity": 2}).json()
    assert _check(second, "own_max")["blocking"]


def test_duplicate_prevention(auth_client, db, setup):
    p, a, _ = setup
    _stock(db, p, a, 5000)
    assert auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id}).status_code == 201
    r = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id})
    assert r.status_code == 409 and "Er staat al een aankoop open" in r.json()["detail"]


def test_full_flow_confirm_then_register_order(auth_client, db, setup):
    p, a, _ = setup
    _stock(db, p, a, 5000)
    d = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id, "quantity": 1}).json()
    # Ordering before confirming is refused.
    r = auth_client.post(f"/api/purchases/{d['id']}/order", json={"quantity": 1, "unit_price_cents": 5000})
    assert r.status_code == 409
    # Confirmation must be explicit.
    assert auth_client.post(f"/api/purchases/{d['id']}/confirm", json={}).status_code == 422
    assert auth_client.post(f"/api/purchases/{d['id']}/confirm", json={"i_confirm": False}).status_code == 422
    assert auth_client.post(f"/api/purchases/{d['id']}/status", json={"status": "cart_prepared"}).json()["status"] == "cart_prepared"
    c = auth_client.post(f"/api/purchases/{d['id']}/confirm", json={"i_confirm": True}).json()
    assert c["confirmed"] and c["status"] == "user_confirmed" and c["user_confirmed"]
    o = auth_client.post(f"/api/purchases/{d['id']}/order",
                         json={"quantity": 1, "unit_price_cents": 4900, "shipping_cents": 395, "order_reference": "A-1"}).json()
    assert o["status"] == "ordered" and o["total_cents"] == 5295
    h = auth_client.get("/api/purchase-history").json()
    assert len(h) == 1 and h[0]["total_cents"] == 5295 and h[0]["order_reference"] == "A-1"
    assert auth_client.get("/api/budget").json()["spent_cents"] == 5295
    assert auth_client.delete(f"/api/purchases/{d['id']}").status_code == 409


def test_confirm_rechecks_and_fails_when_stock_gone(auth_client, db, setup):
    p, a, _ = setup
    _stock(db, p, a, 5000, minutes_ago=10)
    d = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id}).json()
    _stock(db, p, a, None, minutes_ago=1, status=StockStatus.out_of_stock)
    c = auth_client.post(f"/api/purchases/{d['id']}/confirm", json={"i_confirm": True}).json()
    assert c["confirmed"] is False and c["status"] == "evaluating" and not c["user_confirmed"]


def test_shipping_and_free_shipping(auth_client, db, setup):
    p, a, _ = setup
    a.default_shipping_cents, a.free_shipping_from_cents = 495, 10000; db.commit()
    _stock(db, p, a, 5000)
    d = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": a.id, "quantity": 1}).json()
    assert d["shipping_cents"] == 495 and d["total_cents"] == 5495
    d = auth_client.patch(f"/api/purchases/{d['id']}/quantity", json={"quantity": 2}).json()
    assert d["shipping_cents"] == 0 and d["total_cents"] == 10000


# ---------- acquisition ----------
def _three_shops(db, p):
    a, b = db.query(Shop).filter_by(name="Alpha").one(), db.query(Shop).filter_by(name="Beta").one()
    c = _shop(db, "Gamma")
    _stock(db, p, a, 5000); _stock(db, p, b, 5200); _stock(db, p, c, 5400)
    db.add_all([ProductWatchlist(product_id=p.id, shop_id=a.id, max_per_order=2),
                ProductWatchlist(product_id=p.id, shop_id=b.id, max_per_order=3),
                ProductWatchlist(product_id=p.id, shop_id=c.id, max_per_order=10)])
    db.commit()
    return a, b, c


def test_plan_cheapest_and_fewest_shops(auth_client, db, setup):
    p, *_ = setup
    _three_shops(db, p)
    cheap = auth_client.post("/api/acquisition/preview", json={"product_id": p.id, "quantity": 6}).json()
    assert [(line["shop"], line["quantity"]) for line in cheap["lines"]] == [("Alpha", 2), ("Beta", 3), ("Gamma", 1)]
    assert cheap["summary"]["total_cents"] == 2 * 5000 + 3 * 5200 + 5400
    assert cheap["summary"]["expected_profit_cents"] > 0
    few = auth_client.post("/api/acquisition/preview", json={"product_id": p.id, "quantity": 6, "strategy": "fewest_shops"}).json()
    assert [(line["shop"], line["quantity"]) for line in few["lines"]] == [("Gamma", 6)]


def test_plan_respects_budget_and_excludes_no_resale(auth_client, db, setup):
    p, *_ = setup
    a, b, c = _three_shops(db, p)
    db.add(ShopRestriction(shop_id=a.id, kind="no_resale")); db.commit()
    get_or_create_settings(db).total_budget_cents = 15000; db.commit()
    d = auth_client.post("/api/acquisition/preview", json={"product_id": p.id, "quantity": 6}).json()
    assert any(e["shop"] == "Alpha" for e in d["summary"]["excluded"])
    assert d["summary"]["total_cents"] <= 15000 and d["summary"]["planned_units"] == 2
    assert d["summary"]["shortfall"] == 4 and d["summary"]["warnings"]


def test_confirm_plan_creates_purchases(auth_client, db, setup):
    p, *_ = setup
    _three_shops(db, p)
    plan = auth_client.post("/api/acquisition/plans", json={"product_id": p.id, "quantity": 4}).json()
    assert plan["status"] == "draft" and len(plan["lines"]) == 2
    r = auth_client.post(f"/api/acquisition/plans/{plan['id']}/confirm").json()
    assert r["plan"]["status"] == "confirmed" and len(r["purchases"]) == 2
    assert all(x["status"] == "ready_for_review" and x["acquisition_plan_id"] == plan["id"] for x in r["purchases"])
    assert auth_client.post(f"/api/acquisition/plans/{plan['id']}/confirm").status_code == 409
    # nothing was ordered
    assert db.query(PurchaseHistory).count() == 0


# ---------- wholesale ----------
def test_supplier_and_quote_compare(auth_client, db, setup):
    p, a, _ = setup
    _stock(db, p, a, 5000)
    r = auth_client.post("/api/suppliers", json={"name": "Groothandel X", "verified": True})
    assert r.status_code == 422  # verified needs a source link
    s = auth_client.post("/api/suppliers", json={"name": "Groothandel X", "country": "NL", "status": "contacted"}).json()
    assert auth_client.post("/api/suppliers", json={"name": "Groothandel X"}).status_code == 409
    auth_client.post(f"/api/suppliers/{s['id']}/quotes", json={
        "product_id": p.id, "description": "ETB case of 10", "unit_price_cents": 4200, "minimum_quantity": 10,
        "shipping_cents": 1500, "resale_permitted": True, "valid_until": (date.today() + timedelta(days=7)).isoformat()})
    auth_client.post(f"/api/suppliers/{s['id']}/quotes", json={
        "product_id": p.id, "description": "old offer", "unit_price_cents": 3000,
        "valid_until": (date.today() - timedelta(days=1)).isoformat()})
    cmp = auth_client.get(f"/api/acquisition/compare?product_id={p.id}&quantity=10").json()
    assert len(cmp["quotes"]) == 2
    expired = next(q for q in cmp["quotes"] if q["description"] == "old offer")
    assert not expired["usable"] and "offerte verlopen" in expired["problems"]
    case = next(q for q in cmp["quotes"] if q["description"] == "ETB case of 10")
    assert case["usable"] and "groothandel niet nagekeken" in case["problems"]
    assert case["total_cents"] == 43500
    assert cmp["cheapest"]["source"] == "Groothandel X"
