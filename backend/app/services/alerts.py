"""Alerts that are not produced by the scanner: release monitoring start and new opportunities.

Every alert is stored once (unique dedupe_key). Alerts based on demo data are marked as demo
and are never sent to Telegram."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Notification, Product


def add_alert(db: Session, *, category: str, key: str, title: str, body: str | None = None, product_id: int | None = None,
              shop_id: int | None = None, url: str | None = None, is_demo: bool = False) -> bool:
    if db.scalar(select(Notification.id).where(Notification.dedupe_key == key)):
        return False
    try:
        with db.begin_nested():
            db.add(Notification(category=category, dedupe_key=key, title=title, body=body, product_id=product_id,
                                shop_id=shop_id, url=url, is_demo=is_demo))
    except IntegrityError:
        return False
    return True


def release_started(db: Session, set_id: int, set_name: str, products: int, schedule_id: int, is_demo: bool) -> None:
    add_alert(db, category="release", key=f"release:{schedule_id}", is_demo=is_demo,
              title=f"Monitoring started: {set_name}",
              body=f"{products} product(s) are now monitored for this release.")


def check_opportunities(db: Session) -> int:
    """Create one alert per product per day when it is rated Interesting or Excellent."""
    from app.services.bootstrap import get_or_create_settings
    from app.services.scoring import evaluate_all
    created = 0
    today = datetime.now(timezone.utc).date().isoformat()
    for e in evaluate_all(db, get_or_create_settings(db), monitored_only=True):
        if e["status"] not in ("excellent", "interesting"):
            continue
        purchase = e["purchase"] or {}
        normal = e["scenarios"]["normal"]
        product = db.get(Product, e["product_id"])
        body = (f"Score {e['score']}/100. Buy at €{purchase.get('price_cents', 0) / 100:.2f}"
                f"{' at ' + purchase['shop'] if purchase.get('shop') else ''}; expected net profit "
                f"€{normal['net_profit_per_unit_cents'] / 100:.2f} per unit ({e['scenarios']['basis']}).")
        if add_alert(db, category="opportunity", key=f"opportunity:{product.id}:{e['status']}:{today}",
                     title=f"{e['status_label']}: {product.name} ({product.language})", body=body,
                     product_id=product.id, shop_id=purchase.get("shop_id"), is_demo=e["is_demo"]):
            created += 1
    db.commit()
    return created
