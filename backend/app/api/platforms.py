"""Sales platforms: per-platform fees and a "where do I keep the most" comparison."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import SalesPlatform
from app.services import platforms as svc
from app.services.bootstrap import get_or_create_settings

router = APIRouter(prefix="/api/platforms", tags=["platforms"], dependencies=[Depends(get_current_user)])


class PlatformIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    commission_pct: float = Field(ge=0, le=100)
    payment_pct: float = Field(ge=0, le=100)
    fixed_fee_cents: int = Field(ge=0, le=100_000)
    commission_cap_cents: int | None = Field(default=None, ge=0)
    enabled: bool = True
    notes: str | None = Field(default=None, max_length=1000)


class NewPlatform(PlatformIn):
    key: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9_]+$")


class CompareIn(BaseModel):
    price_cents: int = Field(ge=0, le=100_000_000)
    cost_cents: int | None = Field(default=None, ge=0)
    shipping_charged_cents: int = Field(default=0, ge=0)
    shipping_cost_cents: int = Field(default=0, ge=0)
    packaging_cents: int = Field(default=0, ge=0)
    prices: dict[str, int] | None = None   # a different asking price per platform (key -> cents)


def _out(p: SalesPlatform) -> dict:
    return {"id": p.id, "key": p.key, "name": p.name, "commission_pct": float(p.commission_pct),
            "payment_pct": float(p.payment_pct), "fixed_fee_cents": p.fixed_fee_cents,
            "commission_cap_cents": p.commission_cap_cents, "enabled": p.enabled, "notes": p.notes,
            "builtin": p.key in {d["key"] for d in svc.DEFAULTS}}


@router.get("")
def list_platforms(db: Session = Depends(get_db)):
    rows = svc.ensure_platforms(db)
    db.commit()
    return [_out(p) for p in rows]


def _apply(p: SalesPlatform, body: PlatformIn, db: Session) -> None:
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    if p.key == "whatnot":   # the Whatnot calculator in simple mode uses the same numbers
        s = get_or_create_settings(db)
        s.whatnot_commission_pct, s.whatnot_processing_pct = body.commission_pct, body.payment_pct
        s.whatnot_processing_fixed_cents = body.fixed_fee_cents


@router.post("", status_code=201)
def add_platform(body: NewPlatform, db: Session = Depends(get_db)):
    svc.ensure_platforms(db)
    if db.scalar(select(SalesPlatform.id).where(SalesPlatform.key == body.key)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Dit platform bestaat al.")
    p = SalesPlatform(key=body.key, sort_order=100, name=body.name, commission_pct=0, payment_pct=0, fixed_fee_cents=0)
    _apply(p, body, db)
    db.add(p)
    db.commit()
    return _out(p)


@router.put("/{platform_id}")
def update_platform(platform_id: int, body: PlatformIn, db: Session = Depends(get_db)):
    p = db.get(SalesPlatform, platform_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Platform niet gevonden.")
    _apply(p, body, db)
    db.commit()
    return _out(p)


@router.delete("/{platform_id}", status_code=204)
def delete_platform(platform_id: int, db: Session = Depends(get_db)):
    p = db.get(SalesPlatform, platform_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Platform niet gevonden.")
    if p.key in {d["key"] for d in svc.DEFAULTS}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Standaardplatformen kun je uitzetten, niet verwijderen.")
    db.delete(p)
    db.commit()
    return Response(status_code=204)


@router.post("/compare")
def compare(body: CompareIn, db: Session = Depends(get_db)):
    rows = svc.ensure_platforms(db)
    db.commit()
    return {"results": svc.compare(rows, body.price_cents, cost_cents=body.cost_cents,
                                   shipping_charged_cents=body.shipping_charged_cents,
                                   shipping_cost_cents=body.shipping_cost_cents, packaging_cents=body.packaging_cents,
                                   prices=body.prices)}
