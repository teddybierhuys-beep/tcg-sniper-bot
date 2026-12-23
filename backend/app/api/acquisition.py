from datetime import date, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.common import conflict, get_or_404
from app.api.deps import get_current_user
from app.api.purchases import prep_out
from app.database.session import get_db
from app.models import AcquisitionPlan, PlanStatus, Product, SupplierLead, SupplierQuote, SupplierStatus
from app.services import acquisition
from app.services.bootstrap import get_or_create_settings
from app.services.purchasing import WorkflowError

router = APIRouter(prefix="/api", tags=["acquisition"], dependencies=[Depends(get_current_user)])


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


# ---------- acquisition plans ----------
class PlanIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=10_000)
    strategy: Literal["cheapest", "fewest_shops"] = "cheapest"
    notes: str | None = Field(default=None, max_length=1000)


def plan_out(p: AcquisitionPlan) -> dict:
    return {"id": p.id, "product_id": p.product_id, "product": p.product.name, "desired_quantity": p.desired_quantity,
            "strategy": p.strategy, "status": p.status.value, "summary": p.summary or {}, "notes": p.notes,
            "created_at": _iso(p.created_at),
            "lines": [{"id": line.id, "shop_id": line.shop_id, "shop": line.shop.name, "quantity": line.planned_quantity,
                       "confirmed_quantity": line.confirmed_quantity, "unit_price_cents": line.unit_price_cents,
                       "shipping_cents": line.shipping_cents,
                       "line_total_cents": line.unit_price_cents * line.planned_quantity + line.shipping_cents,
                       "limit_quantity": line.limit_quantity, "limit_reason": line.limit_reason} for line in p.lines]}


@router.post("/acquisition/preview")
def preview(body: PlanIn, db: Session = Depends(get_db)):
    product = get_or_404(db, Product, body.product_id, "Product")
    return acquisition.build(db, get_or_create_settings(db), product, body.quantity, body.strategy)


@router.get("/acquisition/compare")
def compare(product_id: int, quantity: int = Query(ge=1, le=10_000), db: Session = Depends(get_db)):
    product = get_or_404(db, Product, product_id, "Product")
    return acquisition.compare_sources(db, get_or_create_settings(db), product, quantity)


@router.get("/acquisition/plans")
def list_plans(db: Session = Depends(get_db)):
    rows = db.scalars(select(AcquisitionPlan).options(selectinload(AcquisitionPlan.lines))
                      .order_by(AcquisitionPlan.created_at.desc())).all()
    return [plan_out(p) for p in rows]


@router.post("/acquisition/plans", status_code=201)
def save_plan(body: PlanIn, db: Session = Depends(get_db)):
    product = get_or_404(db, Product, body.product_id, "Product")
    plan = acquisition.save(db, get_or_create_settings(db), product, body.quantity, body.strategy, body.notes)
    db.commit()
    return plan_out(plan)


@router.post("/acquisition/plans/{plan_id}/confirm")
def confirm_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = get_or_404(db, AcquisitionPlan, plan_id, "Plan")
    try:
        created = acquisition.confirm_plan(db, get_or_create_settings(db), plan)
    except WorkflowError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return {"plan": plan_out(plan), "purchases": [prep_out(p) for p in created]}


@router.post("/acquisition/plans/{plan_id}/cancel")
def cancel_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = get_or_404(db, AcquisitionPlan, plan_id, "Plan")
    if plan.status != PlanStatus.draft:
        raise conflict("Alleen een concept kun je annuleren. Annuleer de aankopen zelf bij Aankopen.")
    plan.status = PlanStatus.cancelled
    db.commit()
    return plan_out(plan)


@router.delete("/acquisition/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, AcquisitionPlan, plan_id, "Plan"))
    db.commit()
    return Response(status_code=204)


# ---------- wholesale: supplier leads and quotes ----------
class SupplierIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    website: HttpUrl | None = None
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    contact_email: str | None = Field(default=None, max_length=200)
    contact_phone: str | None = Field(default=None, max_length=60)
    business_requirements: str | None = Field(default=None, max_length=2000)
    product_categories: str | None = Field(default=None, max_length=300)
    minimum_order: str | None = Field(default=None, max_length=200)
    shipping_conditions: str | None = Field(default=None, max_length=2000)
    status: SupplierStatus = SupplierStatus.lead
    verified: bool = False
    source_url: HttpUrl | None = None
    last_verified_at: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class QuoteIn(BaseModel):
    product_id: int | None = None
    description: str = Field(min_length=1, max_length=300)
    unit_price_cents: int = Field(ge=1, le=10_000_000)
    minimum_quantity: int | None = Field(default=None, ge=1)
    shipping_cents: int | None = Field(default=None, ge=0)
    valid_until: date | None = None
    received_at: date | None = None
    resale_permitted: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


def quote_out(q: SupplierQuote, db: Session) -> dict:
    product = db.get(Product, q.product_id) if q.product_id else None
    return {"id": q.id, "supplier_id": q.supplier_id, "product_id": q.product_id, "product": product.name if product else None,
            "description": q.description, "unit_price_cents": q.unit_price_cents, "minimum_quantity": q.minimum_quantity,
            "shipping_cents": q.shipping_cents, "valid_until": q.valid_until.isoformat() if q.valid_until else None,
            "received_at": q.received_at.isoformat() if q.received_at else None,
            "expired": bool(q.valid_until and q.valid_until < date.today()),
            "resale_permitted": q.resale_permitted, "notes": q.notes}


def supplier_out(s: SupplierLead, db: Session) -> dict:
    return {"id": s.id, "name": s.name, "website": s.website, "country": s.country, "contact_email": s.contact_email,
            "contact_phone": s.contact_phone, "business_requirements": s.business_requirements,
            "product_categories": s.product_categories, "minimum_order": s.minimum_order,
            "shipping_conditions": s.shipping_conditions, "status": s.status.value, "verified": s.verified,
            "source_url": s.source_url, "last_verified_at": s.last_verified_at.isoformat() if s.last_verified_at else None,
            "notes": s.notes, "quotes": [quote_out(q, db) for q in s.quotes]}


def _apply(s: SupplierLead, body: SupplierIn) -> None:
    data = body.model_dump()
    for key in ("website", "source_url"):
        data[key] = str(data[key]) if data[key] else None
    if data["verified"] and not data["source_url"]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Vul eerst de link in waar je de gegevens hebt gecontroleerd.")
    for k, v in data.items():
        setattr(s, k, v)


@router.get("/suppliers")
def list_suppliers(db: Session = Depends(get_db)):
    rows = db.scalars(select(SupplierLead).options(selectinload(SupplierLead.quotes)).order_by(SupplierLead.name)).all()
    return [supplier_out(s, db) for s in rows]


@router.post("/suppliers", status_code=201)
def create_supplier(body: SupplierIn, db: Session = Depends(get_db)):
    s = SupplierLead()
    _apply(s, body)
    db.add(s)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise conflict("Er staat al een groothandel met deze naam in je lijst.") from e
    return supplier_out(s, db)


@router.put("/suppliers/{supplier_id}")
def update_supplier(supplier_id: int, body: SupplierIn, db: Session = Depends(get_db)):
    s = get_or_404(db, SupplierLead, supplier_id, "Groothandel")
    _apply(s, body)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise conflict("Er staat al een groothandel met deze naam in je lijst.") from e
    return supplier_out(s, db)


@router.delete("/suppliers/{supplier_id}", status_code=204)
def delete_supplier(supplier_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, SupplierLead, supplier_id, "Groothandel"))
    db.commit()
    return Response(status_code=204)


@router.post("/suppliers/{supplier_id}/quotes", status_code=201)
def add_quote(supplier_id: int, body: QuoteIn, db: Session = Depends(get_db)):
    s = get_or_404(db, SupplierLead, supplier_id, "Groothandel")
    if body.product_id is not None:
        get_or_404(db, Product, body.product_id, "Product")
    q = SupplierQuote(supplier_id=s.id, **body.model_dump())
    db.add(q)
    db.commit()
    return quote_out(q, db)


@router.delete("/suppliers/{supplier_id}/quotes/{quote_id}", status_code=204)
def delete_quote(supplier_id: int, quote_id: int, db: Session = Depends(get_db)):
    q = get_or_404(db, SupplierQuote, quote_id, "Offerte")
    if q.supplier_id != supplier_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offerte niet gevonden.")
    db.delete(q)
    db.commit()
    return Response(status_code=204)
