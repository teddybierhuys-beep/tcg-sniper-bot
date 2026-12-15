from datetime import datetime, timedelta, timezone

from app.models import MarketPriceKind, MarketSale, MatchConfidence, Product, Shop, StockSnapshot, StockStatus


def _product(db, **kw):
    p = Product(name="Booster Box", language="EN", **kw)
    db.add(p); db.commit()
    return p


def _sales(db, p, prices):
    now = datetime.now(timezone.utc)
    for i, c in enumerate(prices):
        db.add(MarketSale(product_id=p.id, source="cardmarket", kind=MarketPriceKind.completed_sale, price_cents=c,
                          observed_at=now - timedelta(days=i), match_confidence=MatchConfidence.verified))
    db.commit()


def test_manual_lot_sales_and_profit(auth_client, db):
    p = _product(db, expected_resale_cents=15000)
    lot = auth_client.post("/api/inventory/lots", json={"product_id": p.id, "quantity": 4, "unit_price_cents": 10000,
                                                         "shipping_cents": 800, "location": "Shelf A"}).json()
    assert lot["source"] == "manual" and lot["total_cents"] == 40800 and lot["unit_cost_cents"] == 10200
    assert lot["value_basis"] == "estimate" and lot["market_value_cents"] == 60000
    # sell 1 for 150 with 9 fees and 6 shipping -> 150 - 15 - 102 = 33
    lot = auth_client.post(f"/api/inventory/lots/{lot['id']}/sales", json={
        "quantity": 1, "sale_price_cents": 15000, "platform": "cardmarket", "fees_cents": 900, "shipping_cost_cents": 600}).json()
    assert lot["sold"] == 1 and lot["remaining"] == 3 and lot["realized_profit_cents"] == 3300
    # can't sell more than remaining
    r = auth_client.post(f"/api/inventory/lots/{lot['id']}/sales", json={"quantity": 4, "sale_price_cents": 1, "platform": "ebay"})
    assert r.status_code == 409
    inv = auth_client.get("/api/inventory").json()["summary"]
    assert inv["units_on_hand"] == 3 and inv["units_sold"] == 1 and inv["realized_profit_cents"] == 3300
    assert inv["cost_on_hand_cents"] == 30600 and inv["units_valued_by_estimate"] == 3
    # market data replaces the estimate
    _sales(db, p, [14000] * 5)
    inv = auth_client.get("/api/inventory").json()
    assert inv["lots"][0]["value_basis"] == "market" and inv["summary"]["market_value_cents"] == 42000
    # lot with sales can't be deleted; after deleting the sale it can
    assert auth_client.delete(f"/api/inventory/lots/{lot['id']}").status_code == 409
    auth_client.delete(f"/api/sales/{lot['sales'][0]['id']}")
    assert auth_client.delete(f"/api/inventory/lots/{lot['id']}").status_code == 204


def test_no_value_without_data(auth_client, db):
    p = _product(db)
    auth_client.post("/api/inventory/lots", json={"product_id": p.id, "quantity": 2, "unit_price_cents": 5000})
    s = auth_client.get("/api/inventory").json()["summary"]
    assert s["market_value_cents"] is None and s["unrealized_profit_cents"] is None and s["units_without_value"] == 2


def test_order_creates_inventory_and_bought_deal(auth_client, db):
    p = _product(db, expected_resale_cents=9000)
    shop = Shop(name="Alpha", website="https://alpha.example", country="NL"); db.add(shop); db.commit()
    db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, price_cents=5000, stock_status=StockStatus.in_stock,
                         observed_at=datetime.now(timezone.utc), source="manual")); db.commit()
    prep = auth_client.post("/api/purchases", json={"product_id": p.id, "shop_id": shop.id, "quantity": 2}).json()
    auth_client.post(f"/api/purchases/{prep['id']}/confirm", json={"i_confirm": True})
    auth_client.post(f"/api/purchases/{prep['id']}/order", json={"quantity": 2, "unit_price_cents": 5000})
    inv = auth_client.get("/api/inventory").json()
    assert inv["lots"][0]["source"] == "app" and inv["lots"][0]["remaining"] == 2
    lot_id = inv["lots"][0]["id"]
    assert auth_client.delete(f"/api/inventory/lots/{lot_id}").status_code == 409
    deals = auth_client.get("/api/deals").json()
    assert deals["summary"]["bought"] == 1
    d = deals["deals"][0]
    assert d["decision"] == "bought" and d["buy_price_cents"] == 5000 and d["expected_profit_cents"] is not None
    assert d["retro"]["units_bought"] == 2 and d["retro"]["realized_profit_cents"] is None
    auth_client.post(f"/api/inventory/lots/{lot_id}/sales", json={"quantity": 1, "sale_price_cents": 9000, "platform": "vinted"})
    d = auth_client.get("/api/deals").json()["deals"][0]
    assert d["retro"]["units_sold"] == 1 and d["retro"]["realized_profit_cents"] == 4000
    assert "vs_expected_per_unit_cents" in d["retro"]
    # bought can't be turned into skipped
    assert auth_client.patch(f"/api/deals/{d['id']}", json={"decision": "skipped"}).status_code == 409
    monthly = auth_client.get("/api/budget/monthly").json()
    assert monthly[-1]["spent_cents"] == 10000 and monthly[-1]["revenue_cents"] == 9000


def test_skipped_deal_with_hindsight(auth_client, db):
    p = _product(db, target_price_cents=10000)
    _sales(db, p, [13000] * 6)
    assert auth_client.post("/api/deals", json={"product_id": p.id, "decision": "bought"}).status_code == 422
    d = auth_client.post("/api/deals", json={"product_id": p.id, "decision": "skipped", "reason": "Too expensive"}).json()
    assert d["buy_price_cents"] == 10000 and d["market_median_cents"] == 13000
    _sales(db, p, [16000] * 30)
    d = auth_client.get("/api/deals").json()["deals"][0]
    assert d["retro"]["market_median_now_cents"] == 16000 and d["retro"]["median_change_pct"] > 0
    assert d["retro"]["hypothetical_profit_per_unit_cents"] is not None
    assert auth_client.patch(f"/api/deals/{d['id']}", json={"decision": "watching", "reason": "maybe later"}).json()["decision"] == "watching"
