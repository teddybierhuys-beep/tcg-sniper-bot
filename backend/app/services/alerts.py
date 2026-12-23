"""Alerts that are not produced by the scanner: release monitoring start and new opportunities.

Every alert is stored once (unique dedupe_key). Alerts based on demo data are marked as demo
and are never sent to Telegram."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.nl import euro
from app.database.tenancy import current_workspace
from app.models import Notification, Product, Workspace


def add_alert(db: Session, *, category: str, key: str, title: str, body: str | None = None, product_id: int | None = None,
              shop_id: int | None = None, url: str | None = None, is_demo: bool = False,
              workspace_id: int | None = None) -> bool:
    """Store an alert for one business (default: the workspace the session is scoped to)."""
    wid = workspace_id or current_workspace(db)
    if wid is None:
        raise ValueError("add_alert needs a workspace")
    if db.scalar(select(Notification.id).where(Notification.dedupe_key == key, Notification.workspace_id == wid)):
        return False
    try:
        with db.begin_nested():
            db.add(Notification(category=category, dedupe_key=key, title=title, body=body, product_id=product_id,
                                shop_id=shop_id, url=url, is_demo=is_demo, workspace_id=wid))
    except IntegrityError:
        return False
    return True


def alert_everyone(db: Session, **kw) -> bool:
    """An alert about shared shop data (e.g. a new product page): for the current business when the
    session is scoped, otherwise for every business that currently has access."""
    from app.services.billing import has_access
    if current_workspace(db) is not None:
        return add_alert(db, **kw)
    created = False
    for ws in db.scalars(select(Workspace)).all():
        if has_access(ws):
            created = add_alert(db, workspace_id=ws.id, **kw) or created
    return created


def release_started(db: Session, set_id: int, set_name: str, products: int, schedule_id: int, is_demo: bool) -> None:
    add_alert(db, category="release", key=f"release:{schedule_id}", is_demo=is_demo,
              title=f"Volgen begonnen: {set_name}",
              body=f"{products} {'product wordt' if products == 1 else 'producten worden'} nu gevolgd voor deze release.")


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
        body = (f"Score {e['score']} van 100. Te koop voor {euro(purchase.get('price_cents', 0))}"
                f"{' bij ' + purchase['shop'] if purchase.get('shop') else ''}. Verwachte nettowinst "
                f"{euro(normal['net_profit_per_unit_cents'])} per stuk ({e['scenarios']['basis']}).")
        if add_alert(db, category="opportunity", key=f"opportunity:{product.id}:{e['status']}:{today}",
                     title=f"{e['status_label']}: {product.name} ({product.language})", body=body,
                     product_id=product.id, shop_id=purchase.get("shop_id"), is_demo=e["is_demo"]):
            created += 1
    db.commit()
    return created
