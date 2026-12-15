from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import PokemonSet, Product, ProductCategory, Shop, StockSnapshot, StockStatus


def test_builtin_categories_created(client, db):
    names = {c.name for c in db.query(ProductCategory)}
    assert {"Booster box", "Elite Trainer Box", "Tin"} <= names


def test_duplicate_stock_snapshot_rejected(db):
    shop = Shop(name="S", website="https://example.org", country="NL")
    product = Product(name="P", language="EN")
    db.add_all([shop, product]); db.flush()
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db.add(StockSnapshot(product_id=product.id, shop_id=shop.id, observed_at=t,
                         stock_status=StockStatus.in_stock, source="manual"))
    db.commit()
    db.add(StockSnapshot(product_id=product.id, shop_id=shop.id, observed_at=t,
                         stock_status=StockStatus.in_stock, source="manual"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_same_set_code_allowed_per_language_only(db):
    db.add(PokemonSet(name="Set", code="ABC", language="EN")); db.commit()
    db.add(PokemonSet(name="Set NL", code="ABC", language="NL")); db.commit()  # different language: fine
    db.add(PokemonSet(name="Dup", code="ABC", language="EN"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_settings_roundtrip(auth_client):
    assert auth_client.get("/api/settings").json()["currency"] == "EUR"
    r = auth_client.put("/api/settings", json={"theme": "light"})
    assert r.json()["theme"] == "light"
    assert auth_client.put("/api/settings", json={"theme": "purple"}).status_code == 422
