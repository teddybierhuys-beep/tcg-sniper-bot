"""Connect a Whatnot account (read-only) and see what was synced.

The token is checked with Whatnot, stored encrypted, and never sent back to the browser.
"""
from datetime import timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import get_or_404
from app.api.deps import get_current_user
from app.core.security import encrypt_secret
from app.database.session import SessionLocal, get_db
from app.database.tenancy import set_workspace
from app.models import Product, User, WhatnotConnection, WhatnotItemState, WhatnotLink, WhatnotListing, WhatnotOrderItem
from app.services import plans
from app.services import whatnot_sync as ws

router = APIRouter(prefix="/api/whatnot", tags=["whatnot"])


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def _sync_in_background(workspace_id: int) -> None:
    with SessionLocal() as db:
        set_workspace(db, workspace_id)
        ws.run_sync(db)


def _product_name(db: Session, product_id: int | None) -> str | None:
    p = db.get(Product, product_id) if product_id else None
    return p.name if p else None


def _item_out(db: Session, i: WhatnotOrderItem) -> dict:
    return {"id": i.id, "title": i.title, "quantity": i.quantity, "unit_price_cents": i.unit_price_cents,
            "currency": i.currency, "fees_cents": i.fees_cents, "state": i.state.value, "order_status": i.order_status,
            "transaction_type": i.transaction_type, "ordered_at": _iso(i.ordered_at), "order_url": i.order_url,
            "product_id": i.product_id, "product": _product_name(db, i.product_id),
            "link_key": ws.product_key(i.whatnot_product_id) if i.whatnot_product_id else ws.title_key(i.title)}


@router.get("")
def overview(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conn = ws.connection(db)
    links = dict(db.execute(select(WhatnotLink.key, WhatnotLink.product_id)).all())
    listings = db.scalars(select(WhatnotListing).order_by(WhatnotListing.title, WhatnotListing.variant)).all()
    open_items = db.scalars(select(WhatnotOrderItem).where(WhatnotOrderItem.state.in_(
        [*ws.OPEN_STATES, WhatnotItemState.other_currency])).order_by(WhatnotOrderItem.ordered_at.desc()).limit(100)).all()
    recent = db.scalars(select(WhatnotOrderItem).order_by(WhatnotOrderItem.ordered_at.desc(), WhatnotOrderItem.id.desc())
                        .limit(15)).all()
    booked = db.scalar(select(func.count(WhatnotOrderItem.id)).where(WhatnotOrderItem.state == WhatnotItemState.booked)) or 0
    return {
        "connected": conn is not None,
        "token_hint": conn.token_hint if conn else None,
        "connected_at": _iso(conn.created_at) if conn else None,
        "last_sync_at": _iso(conn.last_sync_at) if conn else None,
        "last_error": conn.last_error if conn else None,
        "syncing": ws.sync_lock.locked(),
        "booked_sales": booked,
        "listings": [{"id": r.id, "title": r.title, "variant": r.variant, "sku": r.sku, "price_cents": r.price_cents,
                      "cost_cents": r.cost_cents, "currency": r.currency, "available_quantity": r.available_quantity,
                      "url": r.url, "link_key": ws.product_key(r.whatnot_product_id),
                      "product": _product_name(db, links.get(ws.product_key(r.whatnot_product_id)))} for r in listings],
        "listed_units": sum(r.available_quantity for r in listings),
        "open_items": [_item_out(db, i) for i in open_items],
        "recent": [_item_out(db, i) for i in recent],
        "products": [{"id": p.id, "name": p.name} for p in db.scalars(
            select(Product).where(Product.is_demo.is_(False)).order_by(Product.name)).all()],
    }


class ConnectIn(BaseModel):
    token: str = Field(min_length=12, max_length=500)


@router.post("/connect")
def connect(body: ConnectIn, background: BackgroundTasks, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    plans.require_feature(user.workspace, "connections")
    token = body.token.strip()
    if not token.startswith("wn_"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Dit lijkt geen Whatnot-sleutel. Een sleutel begint met wn_pat_tk_.")
    client = ws.make_client(token)
    try:
        ws.check_token(client)
    except ws.WhatnotApiError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    finally:
        client.close()
    conn = ws.connection(db)
    if conn is None:
        conn = WhatnotConnection(token_encrypted="", token_hint="")
        db.add(conn)
    conn.token_encrypted, conn.token_hint = encrypt_secret(token), token[-4:]
    conn.connected_by_user_id, conn.last_error = user.id, None
    db.commit()
    background.add_task(_sync_in_background, user.workspace_id)   # the first fetch can take a while
    return {"connected": True, "token_hint": conn.token_hint}


@router.delete("/connect", status_code=204, dependencies=[Depends(get_current_user)])
def disconnect(db: Session = Depends(get_db)):
    """Forget the token. Sales already booked stay in the inventory."""
    conn = ws.connection(db)
    if conn:
        db.delete(conn)
        db.commit()


@router.post("/sync")
def sync_now(background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if ws.connection(db) is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Whatnot is nog niet gekoppeld.")
    plans.require_feature(user.workspace, "connections")
    if ws.sync_lock.locked():
        return {"started": False, "syncing": True}
    background.add_task(_sync_in_background, user.workspace_id)
    return {"started": True, "syncing": True}


class LinkIn(BaseModel):
    link_key: str = Field(min_length=3, max_length=300, pattern=r"^[pt]:")
    product_id: int | None = None
    product_name: str | None = Field(default=None, min_length=2, max_length=200)
    language: str = Field(default="EN", pattern=r"^[A-Z]{2,3}$")


@router.post("/link", dependencies=[Depends(get_current_user)])
def link(body: LinkIn, db: Session = Depends(get_db)):
    """'This Whatnot product is that product in my stock.' Remembered for every later sale."""
    if body.product_id:
        product = get_or_404(db, Product, body.product_id, "Product")
    elif body.product_name:
        name = body.product_name.strip()
        product = db.scalar(select(Product).where(func.lower(Product.name) == name.lower(), Product.language == body.language,
                                                  Product.is_demo.is_(False)))
        if product is None:
            product = Product(name=name, language=body.language)
            db.add(product)
            db.flush()
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Kies een product of typ de naam.")
    ws.set_link(db, body.link_key, product.id)
    booked = ws.retry_open_items(db)
    db.commit()
    return {"product_id": product.id, "product": product.name, "booked": booked, **ws.open_counts(db)}
