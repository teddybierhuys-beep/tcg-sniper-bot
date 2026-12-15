from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import conflict, get_or_404
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import (
    BudgetAllocation, BudgetScope, PokemonSet, Product, PurchaseHistory, PurchasePreparation, PurchaseStatus, Shop,
)
from app.services.bootstrap import get_or_create_settings
from app.services.purchasing import (
    WorkflowError, allocation_usage, budget_status, confirm, create_preparation, register_order, run_verification,
    set_status,
)

router = APIRouter(prefix="/api", tags=["purchases"], dependencies=[Depends(get_current_user)])


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def _bad(e: WorkflowError) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(e))


def prep_out(p: PurchasePreparation) -> dict:
    return {"id": p.id, "product_id": p.product_id, "product": p.product.name, "language": p.product.language,
            "shop_id": p.shop_id, "shop": p.shop.name, "acquisition_plan_id": p.acquisition_plan_id,
            "quantity": p.quantity, "unit_price_cents": p.unit_price_cents, "shipping_cents": p.shipping_cents,
            "total_cents": p.total_cents, "expected_profit_cents": p.expected_profit_cents,
            "opportunity_score": p.opportunity_score, "product_url": p.product_url, "status": p.status.value,
            "checks": p.checks or [], "checked_at": _iso(p.checked_at), "user_confirmed": p.user_confirmed,
            "confirmed_at": _iso(p.confirmed_at), "ordered_at": _iso(p.ordered_at), "order_reference": p.order_reference,
            "status_note": p.status_note, "is_demo": p.is_demo, "created_at": _iso(p.created_at)}


class PrepIn(BaseModel):
    product_id: int
    shop_id: int
    quantity: int = Field(default=1, ge=1, le=1000)
    note: str | None = Field(default=None, max_length=1000)


class QuantityIn(BaseModel):
    quantity: int = Field(ge=1, le=1000)


class StatusIn(BaseModel):
    status: Literal["cart_prepared", "ready_for_review", "cancelled", "failed"]
    note: str | None = Field(default=None, max_length=1000)


class ConfirmIn(BaseModel):
    # Must be sent explicitly: a purchase is never confirmed by default.
    i_confirm: Literal[True]


class OrderIn(BaseModel):
    quantity: int = Field(ge=1, le=1000)
    unit_price_cents: int = Field(ge=0, le=10_000_000)
    shipping_cents: int = Field(default=0, ge=0, le=1_000_000)
    order_reference: str | None = Field(default=None, max_length=120)
    ordered_at: datetime | None = None


def _load(db: Session, prep_id: int) -> PurchasePreparation:
    return get_or_404(db, PurchasePreparation, prep_id, "Purchase")


# ---------- purchase preparations ----------
@router.get("/purchases")
def list_purchases(state: Literal["active", "closed", "all"] = "active", db: Session = Depends(get_db)):
    stmt = select(PurchasePreparation).order_by(PurchasePreparation.updated_at.desc())
    closed = (PurchaseStatus.ordered, PurchaseStatus.failed, PurchaseStatus.cancelled)
    if state == "active":
        stmt = stmt.where(PurchasePreparation.status.not_in(closed))
    elif state == "closed":
        stmt = stmt.where(PurchasePreparation.status.in_(closed))
    return [prep_out(p) for p in db.scalars(stmt).all()]


@router.post("/purchases", status_code=201)
def create_purchase(body: PrepIn, db: Session = Depends(get_db)):
    product = get_or_404(db, Product, body.product_id, "Product")
    shop = get_or_404(db, Shop, body.shop_id, "Shop")
    try:
        prep = create_preparation(db, get_or_create_settings(db), product, shop, body.quantity, note=body.note)
    except WorkflowError as e:
        raise _bad(e) from e
    db.commit()
    return prep_out(prep)


@router.get("/purchases/{prep_id}")
def get_purchase(prep_id: int, db: Session = Depends(get_db)):
    return prep_out(_load(db, prep_id))


@router.post("/purchases/{prep_id}/verify")
def verify_purchase(prep_id: int, db: Session = Depends(get_db)):
    prep = _load(db, prep_id)
    try:
        run_verification(db, prep, get_or_create_settings(db))
    except WorkflowError as e:
        raise _bad(e) from e
    db.commit()
    return prep_out(prep)


@router.patch("/purchases/{prep_id}/quantity")
def change_quantity(prep_id: int, body: QuantityIn, db: Session = Depends(get_db)):
    prep = _load(db, prep_id)
    if prep.status in (PurchaseStatus.user_confirmed, PurchaseStatus.ordered, PurchaseStatus.failed, PurchaseStatus.cancelled):
        raise conflict(f"The quantity can't be changed once the purchase is '{prep.status.value}'.")
    prep.quantity = body.quantity
    # A changed quantity always needs a new review.
    prep.status = PurchaseStatus.detected
    run_verification(db, prep, get_or_create_settings(db))
    db.commit()
    return prep_out(prep)


@router.post("/purchases/{prep_id}/status")
def change_status(prep_id: int, body: StatusIn, db: Session = Depends(get_db)):
    prep = _load(db, prep_id)
    try:
        set_status(prep, PurchaseStatus(body.status), body.note)
    except WorkflowError as e:
        raise _bad(e) from e
    db.commit()
    return prep_out(prep)


@router.post("/purchases/{prep_id}/confirm")
def confirm_purchase(prep_id: int, body: ConfirmIn, db: Session = Depends(get_db)):
    prep = _load(db, prep_id)
    try:
        res = confirm(db, prep, get_or_create_settings(db))
    except WorkflowError as e:
        raise _bad(e) from e
    db.commit()
    out = prep_out(prep)
    out["confirmed"] = res.passed
    return out


@router.post("/purchases/{prep_id}/order")
def mark_ordered(prep_id: int, body: OrderIn, db: Session = Depends(get_db)):
    prep = _load(db, prep_id)
    try:
        register_order(db, prep, body.quantity, body.unit_price_cents, body.shipping_cents, body.order_reference,
                       body.ordered_at)
    except WorkflowError as e:
        raise _bad(e) from e
    db.commit()
    return prep_out(prep)


@router.delete("/purchases/{prep_id}", status_code=204)
def delete_purchase(prep_id: int, db: Session = Depends(get_db)):
    prep = _load(db, prep_id)
    if prep.status == PurchaseStatus.ordered:
        raise conflict("An ordered purchase is part of your history and can't be deleted.")
    db.delete(prep)
    db.commit()
    return Response(status_code=204)


@router.get("/purchase-history")
def purchase_history(db: Session = Depends(get_db)):
    rows = db.scalars(select(PurchaseHistory).order_by(PurchaseHistory.ordered_at.desc())).all()
    out = []
    for h in rows:
        product, shop = db.get(Product, h.product_id), db.get(Shop, h.shop_id) if h.shop_id else None
        out.append({"id": h.id, "preparation_id": h.preparation_id, "product_id": h.product_id, "product": product.name,
                    "shop_id": h.shop_id, "shop": shop.name if shop else None, "quantity": h.quantity,
                    "unit_price_cents": h.unit_price_cents, "shipping_cents": h.shipping_cents, "total_cents": h.total_cents,
                    "order_reference": h.order_reference, "ordered_at": _iso(h.ordered_at), "is_demo": h.is_demo})
    return out


# ---------- budget ----------
class BudgetIn(BaseModel):
    total_budget_cents: int | None = Field(ge=0, le=1_000_000_000)
    max_purchase_cents: int | None = Field(ge=0, le=1_000_000_000)


class AllocationIn(BaseModel):
    scope: BudgetScope
    scope_id: int
    limit_cents: int = Field(ge=0, le=1_000_000_000)
    notes: str | None = Field(default=None, max_length=500)


def _scope_name(db: Session, scope: str, scope_id: int) -> str | None:
    model = {"set": PokemonSet, "product": Product, "shop": Shop}[scope]
    obj = db.get(model, scope_id)
    return obj.name if obj else None


@router.get("/budget")
def get_budget(db: Session = Depends(get_db)):
    settings = get_or_create_settings(db)
    allocations = allocation_usage(db)
    for a in allocations:
        a["name"] = _scope_name(db, a["scope"], a["scope_id"])
    return {**budget_status(db, settings), "allocations": allocations}


@router.put("/budget")
def update_budget(body: BudgetIn, db: Session = Depends(get_db)):
    settings = get_or_create_settings(db)
    settings.total_budget_cents = body.total_budget_cents
    settings.max_purchase_cents = body.max_purchase_cents
    db.commit()
    return get_budget(db)


@router.post("/budget/allocations", status_code=201)
def add_allocation(body: AllocationIn, db: Session = Depends(get_db)):
    if _scope_name(db, body.scope.value, body.scope_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{body.scope.value.capitalize()} not found")
    exists = db.scalar(select(BudgetAllocation).where(BudgetAllocation.scope == body.scope,
                                                      BudgetAllocation.scope_id == body.scope_id))
    if exists:
        raise conflict("There is already a budget for this item. Change or delete that one.")
    db.add(BudgetAllocation(**body.model_dump()))
    db.commit()
    return get_budget(db)


@router.put("/budget/allocations/{allocation_id}")
def update_allocation(allocation_id: int, body: AllocationIn, db: Session = Depends(get_db)):
    a = get_or_404(db, BudgetAllocation, allocation_id, "Budget allocation")
    a.limit_cents, a.notes = body.limit_cents, body.notes
    db.commit()
    return get_budget(db)


@router.delete("/budget/allocations/{allocation_id}", status_code=204)
def delete_allocation(allocation_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, BudgetAllocation, allocation_id, "Budget allocation"))
    db.commit()
    return Response(status_code=204)
