import json
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import get_settings
from app.core.logging import RedactingFilter
from app.models import (
    MarketListingStats, MarketPriceKind, MarketSale, MatchConfidence, Notification, Product, Shop, StockSnapshot,
    StockStatus,
)
from app.services import analyst, telegram
from app.services.alerts import check_opportunities
from app.services.bootstrap import get_or_create_settings
from app.services.intelligence import restock_overview, saturation

NOW = datetime.now(timezone.utc)


# ---------- Telegram ----------
@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setattr(get_settings(), "telegram_bot_token", "123456:SECRETtoken_abc")
    sent: list[dict] = []
    state = {"status": 200}

    def handler(request: httpx.Request) -> httpx.Response:
        if state["status"] == 429:
            return httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 30}})
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True, "result": {}})

    return SimpleNamespace(client=httpx.Client(transport=httpx.MockTransport(handler)), sent=sent, state=state)


def _note(db, key, *, demo=False, category="restock", age_hours=0):
    db.add(Notification(category=category, title=f"Back in stock {key}", dedupe_key=key, is_demo=demo,
                        url="https://shop.example/p", created_at=NOW - timedelta(hours=age_hours)))
    db.commit()


def test_telegram_sends_real_alerts_once(db, bot):
    s = get_or_create_settings(db)
    s.telegram_enabled, s.telegram_chat_id = True, "1234"
    db.commit()
    _note(db, "a"); _note(db, "demo", demo=True); _note(db, "old", age_hours=48)
    _note(db, "drop", category="price_drop")
    s.telegram_categories = ["restock"]; db.commit()
    assert telegram.deliver_pending(db, s, bot.client) == 1
    assert len(bot.sent) == 1 and "Back in stock a" in bot.sent[0]["text"] and bot.sent[0]["chat_id"] == "1234"
    assert telegram.deliver_pending(db, s, bot.client) == 0   # never twice
    demo = db.query(Notification).filter_by(dedupe_key="demo").one()
    assert demo.sent_at is None                                 # demo alerts are never sent


def test_telegram_stops_on_rate_limit(db, bot):
    s = get_or_create_settings(db)
    s.telegram_enabled, s.telegram_chat_id = True, "1234"
    db.commit()
    _note(db, "x"); _note(db, "y")
    bot.state["status"] = 429
    assert telegram.deliver_pending(db, s, bot.client) == 0
    assert "Telegram vraagt om 30 seconden te wachten" in s.telegram_last_error and "SECRET" not in s.telegram_last_error


def test_telegram_disabled_without_token(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "telegram_bot_token", "")
    s = get_or_create_settings(db)
    s.telegram_enabled, s.telegram_chat_id = True, "1234"
    _note(db, "z")
    assert telegram.deliver_pending(db, s) == 0


def test_token_is_redacted_from_logs():
    record = logging.LogRecord("httpx", logging.INFO, "", 0, 'HTTP Request: %s %s', ("POST", "https://api.telegram.org/bot123456:SECRETtoken_abc/sendMessage"), None)
    RedactingFilter().filter(record)
    assert "SECRET" not in record.getMessage() and "/bot***" in record.getMessage()


def test_telegram_api(auth_client):
    assert auth_client.put("/api/telegram", json={"enabled": True, "chat_id": None}).status_code == 422
    assert auth_client.put("/api/telegram", json={"enabled": True, "chat_id": "12; drop"}).status_code == 422
    d = auth_client.put("/api/telegram", json={"enabled": True, "chat_id": "-100123", "categories": ["restock"]}).json()
    assert d["enabled"] and d["categories"] == ["restock"]
    assert auth_client.put("/api/telegram", json={"enabled": False, "categories": ["nope"]}).status_code == 422


# ---------- alerts ----------
def test_opportunity_alert_once_per_day_and_demo_flag(db):
    p = Product(name="ETB", language="EN", is_monitored=True)
    shop = Shop(name="Alpha", website="https://a.example", country="NL")
    db.add_all([p, shop]); db.commit()
    db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, stock_status=StockStatus.in_stock, price_cents=4000,
                         observed_at=NOW, source="manual"))
    for i in range(20):
        db.add(MarketSale(product_id=p.id, source="cardmarket", kind=MarketPriceKind.completed_sale, price_cents=9000,
                          observed_at=NOW - timedelta(days=i % 10), match_confidence=MatchConfidence.verified))
    db.commit()
    assert check_opportunities(db) == 1
    assert check_opportunities(db) == 0
    n = db.query(Notification).filter_by(category="opportunity").one()
    assert not n.is_demo and "Score" in n.body


# ---------- restock intelligence ----------
def test_restock_pattern(db):
    p = Product(name="ETB", language="EN"); shop = Shop(name="Alpha", website="https://a.example", country="NL")
    db.add_all([p, shop]); db.commit()
    start = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)   # a Monday, 10:00 Amsterdam
    for week in range(4):
        t = start + timedelta(days=7 * week)
        db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, stock_status=StockStatus.out_of_stock, observed_at=t - timedelta(hours=1), source="x"))
        db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, stock_status=StockStatus.in_stock, price_cents=5000, observed_at=t, source="x"))
        db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, stock_status=StockStatus.out_of_stock, observed_at=t + timedelta(minutes=30), source="x"))
    db.commit()
    r = restock_overview(db)[0]
    assert r["restock_count"] == 4 and r["avg_days_between_restocks"] == 7.0
    assert r["typical_weekday"]["day"] == "maandag" and r["typical_hour"]["hour"] == 10
    assert r["avg_in_stock_minutes"] == 30 and r["confidence"] == "low" and r["next_restock_estimate"]


def test_restock_too_little_data(db):
    p = Product(name="ETB", language="EN"); shop = Shop(name="Alpha", website="https://a.example", country="NL")
    db.add_all([p, shop]); db.commit()
    db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, stock_status=StockStatus.out_of_stock, observed_at=NOW - timedelta(hours=2), source="x"))
    db.add(StockSnapshot(product_id=p.id, shop_id=shop.id, stock_status=StockStatus.in_stock, observed_at=NOW, source="x"))
    db.commit()
    r = restock_overview(db)[0]
    assert r["restock_count"] == 1 and r["confidence"] == "too_little_data" and r["typical_weekday"] is None


# ---------- saturation ----------
def _listing(db, p, count, days_ago):
    db.add(MarketListingStats(product_id=p.id, source="ebay", listing_count=count, observed_at=NOW - timedelta(days=days_ago),
                              match_confidence=MatchConfidence.verified))


def test_saturation_levels(db):
    p = Product(name="ETB", language="EN"); db.add(p); db.commit()
    assert saturation(db, p)["level"] == "unknown"
    _listing(db, p, 40, 30); _listing(db, p, 60, 0)
    for i in range(4):   # 4 sales in 14 days -> 2/week; 60 listings -> 30 weeks of supply
        db.add(MarketSale(product_id=p.id, source="cardmarket", kind=MarketPriceKind.completed_sale, price_cents=9000,
                          observed_at=NOW - timedelta(days=i * 3), match_confidence=MatchConfidence.verified))
    db.commit()
    s = saturation(db, p)
    assert s["level"] == "high" and s["weeks_of_supply"] == 30 and s["listing_trend_pct"] == 50.0

    q = Product(name="Box", language="EN"); db.add(q); db.commit()
    _listing(db, q, 5, 0)
    for i in range(14):
        db.add(MarketSale(product_id=q.id, source="cardmarket", kind=MarketPriceKind.completed_sale, price_cents=9000,
                          observed_at=NOW - timedelta(days=i), match_confidence=MatchConfidence.verified))
    db.commit()
    assert saturation(db, q)["level"] == "low"


# ---------- AI analyst ----------
class FakeClient:
    def __init__(self):
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason="end_turn", model=kw["model"],
                               content=[SimpleNamespace(type="text", text="Based on [inventory.summary] you hold 0 units.")],
                               usage=SimpleNamespace(input_tokens=100, output_tokens=20))


def test_analyst_uses_only_db_brief(db):
    p = Product(name="ETB", language="EN", expected_resale_cents=8000, target_price_cents=5000); db.add(p); db.commit()
    fake = FakeClient()
    r = analyst.ask(db, "What should I do?", client=fake)
    assert r["answer"].startswith("Based on") and not r["refused"]
    call = fake.calls[0]
    assert call["model"] == get_settings().analyst_model and call["fallbacks"] == "default"
    text = call["messages"][0]["content"]
    assert "DATA BRIEF" in text and '"product": "ETB"' in text and "password" not in text.lower()


def test_analyst_off_without_key(auth_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    st = auth_client.get("/api/analyst").json()
    assert st["configured"] is False and "opportunities" in st["brief"]
    r = auth_client.post("/api/analyst/ask", json={"question": "How is my inventory?"})
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]
