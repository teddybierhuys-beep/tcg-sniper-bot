from datetime import datetime, timedelta, timezone

from app.models import (
    PokemonSet, PriceHistory, PriceKind, Product, Shop, StockSnapshot, StockStatus,
)


def test_empty_database_shows_zeros_not_fake_data(auth_client):
    data = auth_client.get("/api/overview").json()
    assert data["demo_data_present"] is False
    assert all(v in (0, None) for v in data["counts"].values())  # None = budget not set
    assert data["recent_price_changes"] == [] and data["recent_scans"] == []
    assert data["charts"]["stock_availability"] == []
    # Modules not built yet are reported as pending, not as zero.
    assert "inventory_value" in data["pending_modules"]
    assert data["counts"]["purchases_active"] == 0 and data["counts"]["budget_total_cents"] is None


def test_in_stock_uses_latest_snapshot_only(auth_client, db):
    shop = Shop(name="Real Shop", website="https://example.org", country="NL")
    product = Product(name="ETB", language="EN", is_monitored=True)
    db.add_all([shop, product]); db.flush()
    now = datetime.now(timezone.utc)
    db.add_all([
        StockSnapshot(product_id=product.id, shop_id=shop.id, observed_at=now - timedelta(hours=2),
                      stock_status=StockStatus.in_stock, source="manual"),
        StockSnapshot(product_id=product.id, shop_id=shop.id, observed_at=now,
                      stock_status=StockStatus.out_of_stock, source="manual"),
    ])
    db.commit()
    counts = auth_client.get("/api/overview").json()["counts"]
    assert counts["products_in_stock"] == 0
    assert counts["products_monitored"] == 1 and counts["shops_total"] == 1


def test_price_change_detected(auth_client, db):
    shop = Shop(name="Real Shop", website="https://example.org", country="NL")
    product = Product(name="Booster Box", language="EN")
    db.add_all([shop, product]); db.flush()
    now = datetime.now(timezone.utc)
    for hours, cents in ((5, 15999), (3, 15999), (1, 14999)):
        db.add(PriceHistory(product_id=product.id, shop_id=shop.id, kind=PriceKind.retail,
                            price_cents=cents, source="manual", observed_at=now - timedelta(hours=hours)))
    db.commit()
    changes = auth_client.get("/api/overview").json()["recent_price_changes"]
    assert len(changes) == 1
    assert changes[0]["old_price_cents"] == 15999 and changes[0]["new_price_cents"] == 14999


def test_upcoming_releases(auth_client, db):
    today = datetime.now(timezone.utc).date()
    db.add_all([
        PokemonSet(name="Future", code="F1", language="EN", release_date=today + timedelta(days=10)),
        PokemonSet(name="Past", code="P1", language="EN", release_date=today - timedelta(days=10)),
    ])
    db.commit()
    releases = auth_client.get("/api/overview").json()["upcoming_releases"]
    assert [r["name"] for r in releases] == ["Future"] and releases[0]["days_until"] == 10


def test_demo_data_is_flagged_and_removable(auth_client):
    assert auth_client.post("/api/demo/seed").status_code == 200
    data = auth_client.get("/api/overview").json()
    assert data["demo_data_present"] is True
    assert data["counts"]["products_total"] == 4
    assert all(s["is_demo"] for s in data["recent_scans"])
    assert auth_client.delete("/api/demo").json()["removed_rows"] > 0
    after = auth_client.get("/api/overview").json()
    assert after["demo_data_present"] is False and after["counts"]["products_total"] == 0


def test_demo_removal_keeps_real_data(auth_client, db):
    db.add(Shop(name="Real Shop", website="https://example.org", country="NL")); db.commit()
    auth_client.post("/api/demo/seed")
    auth_client.delete("/api/demo")
    assert auth_client.get("/api/overview").json()["counts"]["shops_total"] == 1
