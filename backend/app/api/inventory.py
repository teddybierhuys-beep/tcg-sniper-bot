from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import conflict, get_or_404
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import DealDecision, DealRecord, Product, PurchaseHistory, SaleRecord, Shop
from app.services.bootstrap import get_or_create_settings
from app.services.inventory import (
    InventoryError, deal_out, deals_summary, inventory, lot_out, monthly, record_deal, sold_quantity, validate_sale_quantity,
)

router = APIRouter(prefix="/api", tags=["inventory"], dependencies=[Depends(get_current_user)])

PLATFORMS = Literal["whatnot", "cardmarket", "ebay", "vinted", "marktplaats", "local", "other"]


class LotIn(BaseModel):
    """Stock you already owned or bought outside the Purchase Manager."""
    product_id: int
    shop_id: int | None = None
    quantity: int = Field(ge=1, le=10_000)
    unit_price_cents: int = Field(ge=0, le=10_000_000)
    shipping_cents: int = Field(default=0, ge=0, le=1_000_000)
    ordered_at: datetime | None = None
    order_reference: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)


class LotUpdate(BaseModel):
    location: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    # Only for stock you added yourself; what a registered order cost stays as it was recorded.
    quantity: int | None = Field(default=None, ge=1, le=10_000)
    unit_price_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    shipping_cents: int | None = Field(default=None, ge=0, le=1_000_000)
    ordered_at: datetime | None = None


class SaleIn(BaseModel):
    quantity: int = Field(ge=1, le=10_000)
    sale_price_cents: int = Field(ge=0, le=10_000_000)
    platform: PLATFORMS
    fees_cents: int = Field(default=0, ge=0, le=10_000_000)
    shipping_cost_cents: int = Field(default=0, ge=0, le=1_000_000)
    other_costs_cents: int = Field(default=0, ge=0, le=1_000_000)
    sold_at: datetime | None = None
    reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)


def _bad(e: InventoryError) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(e))


# ---------- inventory ----------
@router.get("/inventory")
def get_inventory(db: Session = Depends(get_db)):
    return inventory(db, get_or_create_settings(db))


@router.post("/inventory/lots", status_code=201)
def add_lot(body: LotIn, db: Session = Depends(get_db)):
    product = get_or_404(db, Product, body.product_id, "Product")
    shop = get_or_404(db, Shop, body.shop_id, "Winkel") if body.shop_id else None
    data = body.model_dump(exclude_none=True)
    lot = PurchaseHistory(**data, total_cents=body.unit_price_cents * body.quantity + body.shipping_cents,
                          is_demo=product.is_demo or bool(shop and shop.is_demo))
    db.add(lot)
    db.commit()
    return lot_out(db, lot, get_or_create_settings(db))


@router.patch("/inventory/lots/{lot_id}")
def update_lot(lot_id: int, body: LotUpdate, db: Session = Depends(get_db)):
    lot = get_or_404(db, PurchaseHistory, lot_id, "Voorraadregel")
    lot.location, lot.notes = body.location, body.notes
    changes = {k: v for k, v in body.model_dump(include={"quantity", "unit_price_cents", "shipping_cents", "ordered_at"}).items()
               if v is not None}
    if changes:
        if lot.preparation_id is not None:
            raise conflict("Deze regel hoort bij een vastgelegde bestelling. Je kunt alleen de plek en de notitie aanpassen.")
        sold = sold_quantity(db, lot.id)
        if changes.get("quantity", lot.quantity) < sold:
            raise conflict(f"Je hebt hier al {sold} van verkocht, dus het aantal kan niet lager zijn dan {sold}.")
        for key, value in changes.items():
            setattr(lot, key, value)
        lot.total_cents = lot.unit_price_cents * lot.quantity + lot.shipping_cents
    db.commit()
    return lot_out(db, lot, get_or_create_settings(db))


@router.delete("/inventory/lots/{lot_id}", status_code=204)
def delete_lot(lot_id: int, db: Session = Depends(get_db)):
    lot = get_or_404(db, PurchaseHistory, lot_id, "Voorraadregel")
    if lot.preparation_id is not None:
        raise conflict("Deze regel hoort bij een vastgelegde bestelling en blijft bewaard.")
    if db.scalar(select(SaleRecord.id).where(SaleRecord.lot_id == lot.id).limit(1)):
        raise conflict("Verwijder eerst de verkopen van deze regel.")
    db.delete(lot)
    db.commit()
    return Response(status_code=204)


@router.post("/inventory/lots/{lot_id}/sales", status_code=201)
def add_sale(lot_id: int, body: SaleIn, db: Session = Depends(get_db)):
    lot = get_or_404(db, PurchaseHistory, lot_id, "Voorraadregel")
    try:
        validate_sale_quantity(db, lot, body.quantity)
    except InventoryError as e:
        raise _bad(e) from e
    db.add(SaleRecord(lot_id=lot.id, is_demo=lot.is_demo, **body.model_dump(exclude_none=True)))
    db.commit()
    return lot_out(db, lot, get_or_create_settings(db))


@router.put("/sales/{sale_id}")
def update_sale(sale_id: int, body: SaleIn, db: Session = Depends(get_db)):
    """Correct a typing mistake without deleting the sale first. No date sent = the date stays."""
    sale = get_or_404(db, SaleRecord, sale_id, "Verkoop")
    lot = get_or_404(db, PurchaseHistory, sale.lot_id, "Voorraadregel")
    try:
        validate_sale_quantity(db, lot, body.quantity, exclude_sale_id=sale.id)
    except InventoryError as e:
        raise _bad(e) from e
    for key, value in body.model_dump(exclude={"sold_at"}).items():
        setattr(sale, key, value)
    if body.sold_at is not None:
        sale.sold_at = body.sold_at
    db.commit()
    return lot_out(db, lot, get_or_create_settings(db))


@router.delete("/sales/{sale_id}", status_code=204)
def delete_sale(sale_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, SaleRecord, sale_id, "Verkoop"))
    db.commit()
    return Response(status_code=204)


@router.get("/budget/monthly")
def budget_monthly(months: int = 12, db: Session = Depends(get_db)):
    return monthly(db, max(1, min(months, 60)))


# ---------- deal history ----------
class DealIn(BaseModel):
    product_id: int
    decision: DealDecision
    reason: str | None = Field(default=None, max_length=2000)


class DealUpdate(BaseModel):
    decision: DealDecision
    reason: str | None = Field(default=None, max_length=2000)


@router.get("/deals")
def list_deals(decision: DealDecision | None = None, db: Session = Depends(get_db)):
    settings = get_or_create_settings(db)
    stmt = select(DealRecord).order_by(DealRecord.decided_at.desc())
    if decision:
        stmt = stmt.where(DealRecord.decision == decision)
    items = [deal_out(db, d, settings) for d in db.scalars(stmt).all()]
    return {"summary": deals_summary(items), "deals": items}


@router.post("/deals", status_code=201)
def add_deal(body: DealIn, db: Session = Depends(get_db)):
    product = get_or_404(db, Product, body.product_id, "Product")
    if body.decision == DealDecision.bought:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Gekocht komt hier vanzelf in als je bij Aankopen een bestelling vastlegt.")
    settings = get_or_create_settings(db)
    d = record_deal(db, settings, product, body.decision, body.reason)
    db.commit()
    return deal_out(db, d, settings)


@router.patch("/deals/{deal_id}")
def update_deal(deal_id: int, body: DealUpdate, db: Session = Depends(get_db)):
    d = get_or_404(db, DealRecord, deal_id, "Beslissing")
    if (d.decision == DealDecision.bought) != (body.decision == DealDecision.bought):
        raise conflict("Een aankoop hoort bij een bestelling en kun je niet veranderen in overgeslagen of in de gaten houden.")
    d.decision, d.reason = body.decision, body.reason
    db.commit()
    return deal_out(db, d, get_or_create_settings(db))


@router.delete("/deals/{deal_id}", status_code=204)
def delete_deal(deal_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, DealRecord, deal_id, "Beslissing"))
    db.commit()
    return Response(status_code=204)
