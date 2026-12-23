"""Demo data so the dashboard can be explored before real monitoring runs.

Every row created here has is_demo=True, uses obviously fictional shop names and is
shown with a DEMO badge in the interface. remove_demo_data() deletes all of it.
"""
import random
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    ConnectionStatus, MarketListingStats, MarketPriceKind, MarketSale, MonitoringMethod, Notification, PokemonSet, PriceHistory, PriceKind, Product, ProductCategory,
    DealRecord, PurchaseHistory, PurchasePreparation, SaleRecord, ScannerLog, ScanResult, Shop, StockSnapshot, StockStatus,
)
from app.services.bootstrap import ensure_builtin_data

DEMO_MODELS = (DealRecord, SaleRecord, PurchaseHistory, PurchasePreparation, MarketListingStats, MarketSale, Notification, ScannerLog, PriceHistory, StockSnapshot, Product, PokemonSet, Shop)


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
                              message=None if ok else "Voorbeeld: winkel reageerde niet", is_demo=True))
    # Fictional market data: completed sales and asking prices, clearly marked as demo.
    resale = {0: 21500, 1: 7900, 2: 4200}
    for idx, (product, _) in enumerate(products[:3]):
        base = resale[idx]
        for day in range(days, -1, -2):
            t = now - timedelta(days=day, hours=rng.randint(0, 12))
            db.add(MarketSale(product_id=product.id, source="cardmarket", kind=MarketPriceKind.completed_sale,
                              price_cents=base + rng.randint(-900, 900), observed_at=t, is_demo=True))
            db.add(MarketSale(product_id=product.id, source="cardmarket", kind=MarketPriceKind.asking,
                              price_cents=base + rng.randint(500, 2500), observed_at=t, is_demo=True))
        for day, count in ((28, 40), (14, 46), (0, 55)):
            db.add(MarketListingStats(product_id=product.id, source="cardmarket", observed_at=now - timedelta(days=day),
                                      listing_count=count + idx * 5, lowest_cents=base, highest_cents=base + 3000,
                                      median_cents=base + 1200, match_confidence="verified", is_demo=True))
    db.commit()

