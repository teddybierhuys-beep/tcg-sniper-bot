"""Demo data so the dashboard can be explored before real monitoring runs.

Every row created here has is_demo=True, uses obviously fictional shop names and is
shown with a DEMO badge in the interface. remove_demo_data() deletes all of it.
"""
import random
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    ConnectionStatus, MonitoringMethod, Notification, PokemonSet, PriceHistory, PriceKind, Product, ProductCategory,
    ScannerLog, ScanResult, Shop, StockSnapshot, StockStatus,
)
from app.services.bootstrap import ensure_builtin_data

DEMO_MODELS = (Notification, ScannerLog, PriceHistory, StockSnapshot, Product, PokemonSet, Shop)


def remove_demo_data(db: Session) -> int:
    removed = 0
    for model in DEMO_MODELS:  # children first, because of foreign keys
        removed += db.execute(delete(model).where(model.is_demo)).rowcount or 0
    db.commit()
    return removed


def seed_demo_data(db: Session, days: int = 30, seed: int = 42) -> None:
    ensure_builtin_data(db)
    remove_demo_data(db)
    rng = random.Random(seed)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    cats = {c.name: c for c in db.scalars(select(ProductCategory))}

    shops = [
        Shop(name="[DEMO] Toy Shop Alpha", website="https://example.com/alpha", country="NL",
             monitoring_method=MonitoringMethod.public_page, connection_status=ConnectionStatus.active, is_demo=True),
        Shop(name="[DEMO] Game Store Beta", website="https://example.com/beta", country="BE",
             monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.active, is_demo=True),
    ]
    released = PokemonSet(name="[DEMO] Example Expansion", code="DEMO1", language="EN", region="EU",
                          release_date=date.today() - timedelta(days=60), status="released", is_demo=True)
    upcoming = PokemonSet(name="[DEMO] Upcoming Expansion", code="DEMO2", language="EN", region="EU",
                          release_date=date.today() + timedelta(days=21), status="upcoming", is_demo=True)
    db.add_all([*shops, released, upcoming])
    db.flush()

    products = [
        (Product(name="[DEMO] Example Expansion Booster Box", set_id=released.id, language="EN",
                 category_id=cats["Booster box"].id, is_monitored=True, is_demo=True), 15999),
        (Product(name="[DEMO] Example Expansion Elite Trainer Box", set_id=released.id, language="EN",
                 category_id=cats["Elite Trainer Box"].id, is_monitored=True, is_demo=True), 5499),
        (Product(name="[DEMO] Example Expansion Booster Bundle", set_id=released.id, language="EN",
                 category_id=cats["Booster bundle"].id, is_monitored=True, is_demo=True), 3299),
        (Product(name="[DEMO] Upcoming Expansion Elite Trainer Box", set_id=upcoming.id, language="EN",
                 category_id=cats["Elite Trainer Box"].id, is_monitored=False, is_demo=True), 5499),
    ]
    db.add_all([p for p, _ in products])
    db.flush()

    for day in range(days, -1, -1):
        t = now - timedelta(days=day)
        for product, base_price in products[:3]:
            for shop in shops:
                status = StockStatus.in_stock if rng.random() < 0.45 else StockStatus.out_of_stock
                price = base_price + rng.choice([0, 0, 0, -500, 500, -1000])
                db.add(StockSnapshot(product_id=product.id, shop_id=shop.id, observed_at=t, stock_status=status,
                                     price_cents=price, source="demo", is_demo=True))
                db.add(PriceHistory(product_id=product.id, shop_id=shop.id, kind=PriceKind.retail,
                                    price_cents=price, source="demo", observed_at=t, is_demo=True))
            ok = rng.random() > 0.1
            db.add(ScannerLog(shop_id=shops[0].id, product_id=product.id, started_at=t,
                              finished_at=t + timedelta(seconds=2),
                              result=ScanResult.success if ok else ScanResult.error,
                              message=None if ok else "Demo: simulated timeout", is_demo=True))
    db.commit()
