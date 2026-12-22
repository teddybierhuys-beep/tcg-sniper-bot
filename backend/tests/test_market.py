from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.models import (
    MarketPriceKind, MarketSale, MatchConfidence, Product, Shop, StockSnapshot, StockStatus,
)
from app.services.bootstrap import get_or_create_settings
from app.services.profit import ProfitInput, calculate
from app.services.scoring import evaluate


# ---------- profit maths ----------
def test_profit_example_by_hand():
    r = calculate(ProfitInput(purchase_price_cents=5000, resale_price_cents=8000, inbound_shipping_cents=500,
                              marketplace_fee_pct=5, payment_fee_pct=1, payment_fee_fixed_cents=35,
                              outbound_shipping_cents=500, packaging_cents=100))
    # purchase 50 + 5 = 55; fees 4.00 + 0.80 + 0.35; ship 5; pack 1 -> selling 11.15; net 80 - 55 - 11.15 = 13.85
    assert r["total_purchase_cost_cents"] == 5500
    assert r["total_selling_costs_cents"] == 1115
    assert r["net_profit_cents"] == 1385
    assert r["margin_pct"] == pytest.approx(17.31, abs=0.01)
    assert r["roi_pct"] == pytest.approx(25.18, abs=0.01)
    # break-even: (55 + 0.35 + 5 + 1) / 0.94 = 65.27
    assert r["break_even_resale_cents"] == 6527
    be = calculate(ProfitInput(purchase_price_cents=5000, resale_price_cents=r["break_even_resale_cents"], inbound_shipping_cents=500,
                               marketplace_fee_pct=5, payment_fee_pct=1, payment_fee_fixed_cents=35,
                               outbound_shipping_cents=500, packaging_cents=100))
    assert abs(be["net_profit_cents"]) <= 1


def test_profit_quantity_and_tax():
    r = calculate(ProfitInput(purchase_price_cents=1000, resale_price_cents=2000, quantity=3, tax_pct=20))
    assert r["profit_before_tax_cents"] == 3000 and r["tax_cents"] == 600 and r["net_profit_cents"] == 2400
    assert r["net_profit_per_unit_cents"] == 800
    loss = calculate(ProfitInput(purchase_price_cents=2000, resale_price_cents=1000, tax_pct=20))
    assert loss["tax_cents"] == 0 and loss["net_profit_cents"] == -1000


def test_profit_api(auth_client):
    r = auth_client.post("/api/profit/scenarios", json={"base": {"purchase_price_cents": 5000, "resale_price_cents": 8000},
                                                        "conservative_resale_cents": 6000, "optimistic_resale_cents": 9000})
    d = r.json()
    assert d["conservative"]["net_profit_cents"] == 1000 and d["optimistic"]["net_profit_cents"] == 4000


# ---------- scoring ----------
def _product(db, **kw):
    p = Product(name="ETB", language="EN", target_price_cents=5000, **kw)
    db.add(p); db.commit()
    return p


def _sales(db, p, prices, kind=MarketPriceKind.completed_sale, confidence=MatchConfidence.verified):
    now = datetime.now(timezone.utc)
    for i, c in enumerate(prices):
        db.add(MarketSale(product_id=p.id, source="cardmarket", kind=kind, price_cents=c,
                          observed_at=now - timedelta(days=i % 25), match_confidence=confidence))
    db.commit()


def test_no_data_gives_insufficient(db, client):
    p = Product(name="X", language="EN")
    db.add(p); db.commit()
    assert evaluate(db, p, get_or_create_settings(db))["status"] == "insufficient_data"


def test_without_sales_never_better_than_neutral(db, client):
    p = _product(db, expected_resale_cents=20000)  # huge own estimate
    r = evaluate(db, p, get_or_create_settings(db))
    assert r["status"] in ("neutral", "risky") and not r["scenarios"]["from_market"]
    assert any("Hoogstens neutraal" in n or "doelprijs" in n for n in r["notes"])


def test_high_asking_prices_do_not_make_it_excellent(db, client):
    p = _product(db)
    _sales(db, p, [30000] * 30, kind=MarketPriceKind.asking)
    r = evaluate(db, p, get_or_create_settings(db))
    assert r["status"] == "insufficient_data"  # asking prices are not used as resale value


def test_strong_opportunity_with_real_sales_and_stock(db, client):
    p = _product(db)
    shop = Shop(name="S", website="https://s.example", country="NL")
    db.add(shop); db.flush()
    db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, stock_status=StockStatus.in_stock, price_cents=5000, source="manual"))
    db.commit()
    _sales(db, p, [10000, 10100, 9900, 10050, 9950] * 5)  # 25 stable sales around €100
    r = evaluate(db, p, get_or_create_settings(db))
    assert r["purchase"]["actual"] and r["score"] >= 75 and r["status"] == "excellent"
    keys = {c["key"] for c in r["components"]}
    assert {"price_vs_market", "liquidity", "volatility", "data_quality", "saturation"} <= keys
    assert sum(c["max"] for c in r["components"]) == 100


def test_unverified_keyword_matches_are_ignored(db, client):
    p = _product(db)
    _sales(db, p, [10000] * 20, confidence=MatchConfidence.keyword)
    assert evaluate(db, p, get_or_create_settings(db))["market"]["completed_sales"] is None


def test_not_profitable(db, client):
    p = _product(db)
    _sales(db, p, [5200] * 10)
    assert evaluate(db, p, get_or_create_settings(db))["status"] == "not_profitable"


def test_thresholds_from_settings(auth_client, db):
    p = _product(db)
    _sales(db, p, [7000, 7100, 6900] * 7)
    before = auth_client.get(f"/api/opportunities/{p.id}").json()
    auth_client.put("/api/settings", json={"min_profit_cents": 100000})
    after = auth_client.get(f"/api/opportunities/{p.id}").json()
    assert after["score"] <= before["score"]
    assert any("minimum" in n for n in after["notes"])


# ---------- market + price history API ----------
def test_manual_market_entry_and_history(auth_client, db):
    p = auth_client.post("/api/products", json={"name": "ETB", "language": "EN"}).json()
    for kind, price in (("completed_sale", 8000), ("completed_sale", 8400), ("asking", 9900)):
        r = auth_client.post(f"/api/market/{p['id']}/observations", json={"source": "cardmarket", "kind": kind, "price_cents": price})
        assert r.status_code == 201
    d = auth_client.get(f"/api/market/{p['id']}").json()
    assert d["completed_sales"]["median_cents"] == 8200 and d["asking"]["lowest_cents"] == 9900
    h = auth_client.get(f"/api/prices/{p['id']}?days=7").json()
    assert h["observations"] == {"retail": 0, "completed_sales": 2, "asking": 1}
    assert h["series"][-1]["median_sale_cents"] == 8200 and h["series"][-1]["lowest_listing_cents"] == 9900
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    assert auth_client.post(f"/api/market/{p['id']}/observations", json={"source": "ebay", "kind": "completed_sale",
                            "price_cents": 1, "observed_at": future}).status_code == 422
    obs_id = d["observations"][0]["id"]
    assert auth_client.patch(f"/api/market/observations/{obs_id}", json={"match_confidence": "rejected"}).status_code == 200
    assert auth_client.get(f"/api/market/{p['id']}").json()["completed_sales"]["count"] + \
        (auth_client.get(f"/api/market/{p['id']}").json()["asking"] or {"count": 0})["count"] == 2


def test_ebay_refresh_not_configured(auth_client):
    p = auth_client.post("/api/products", json={"name": "ETB", "language": "EN"}).json()
    assert auth_client.post(f"/api/market/{p['id']}/refresh").status_code == 409
    assert auth_client.get("/api/market/sources").json()["ebay_browse_configured"] is False


def test_ebay_adapter_with_mock(db, monkeypatch):
    from app.adapters import ebay_browse
    from app.core.config import get_settings
    from app.services.market_refresh import refresh_from_ebay
    from app.models import MarketListingStats, ProductIdentifier
    monkeypatch.setattr(get_settings(), "ebay_client_id", "id")
    monkeypatch.setattr(get_settings(), "ebay_client_secret", "secret")
    seen = {}

    def handler(req: httpx.Request):
        if req.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 7200})
        seen.update(dict(req.url.params), market=req.headers.get("X-EBAY-C-MARKETPLACE-ID"))
        return httpx.Response(200, json={"total": 2, "itemSummaries": [
            {"itemId": "v1|1", "title": "ETB", "price": {"value": "89.95", "currency": "EUR"}, "condition": "New", "itemWebUrl": "https://ebay.example/1"},
            {"itemId": "v1|2", "title": "ETB", "price": {"value": "95.00", "currency": "EUR"}, "condition": "New"}]})

    p = Product(name="ETB", language="EN")
    db.add(p); db.flush()
    db.add(ProductIdentifier(product_id=p.id, kind="gtin", value="00820650853470"))
    db.commit()
    client = ebay_browse.EbayBrowseClient(transport=httpx.MockTransport(handler))
    r = refresh_from_ebay(db, p, client)
    assert seen["gtin"] == "820650853470" and seen["market"] == "EBAY_DE"
    assert r["match_confidence"] == "verified" and r["new_listings_stored"] == 2
    rows = db.query(MarketSale).all()
    assert all(x.kind == MarketPriceKind.asking for x in rows)  # never stored as sales
    assert db.query(MarketListingStats).one().listing_count == 2
    assert refresh_from_ebay(db, p, client)["new_listings_stored"] == 0  # de-duplicated by itemId


def test_ebay_keyword_search_needs_review(db, monkeypatch):
    from app.adapters import ebay_browse
    from app.core.config import get_settings
    from app.services.market_refresh import refresh_from_ebay
    monkeypatch.setattr(get_settings(), "ebay_client_id", "id")
    monkeypatch.setattr(get_settings(), "ebay_client_secret", "secret")

    def handler(req):
        if req.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 7200})
        assert "q" in req.url.params
        return httpx.Response(200, json={"total": 1, "itemSummaries": [{"itemId": "x", "price": {"value": "10", "currency": "EUR"}}]})

    p = Product(name="ETB", language="DE")
    db.add(p); db.commit()
    r = refresh_from_ebay(db, p, ebay_browse.EbayBrowseClient(transport=httpx.MockTransport(handler)))
    assert r["match_confidence"] == "keyword"


def test_overview_counts_opportunities_with_demo(auth_client):
    auth_client.post("/api/demo/seed")
    ov = auth_client.get("/api/overview").json()
    assert "opportunities" in ov["counts"] and "opportunities" not in ov["pending_modules"]
    assert auth_client.get("/api/opportunities").json()[0]["is_demo"] is True
