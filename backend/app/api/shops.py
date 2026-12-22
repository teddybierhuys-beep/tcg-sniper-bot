from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.common import conflict, get_or_404
from app.api.deps import get_current_user, require_platform_admin
from app.api.products import _in_use
from app.database.tenancy import without_demo
from app.database.session import get_db
from app.models import (
    AcquisitionPlanLine, ConnectionStatus, ProductWatchlist, PurchasePreparation, Shop, ShopRestriction, StockSnapshot,
)
from app.schemas.catalog import RestrictionIn, RestrictionOut, ShopIn, ShopOut
from app.services.known_shops import add_known_shops

router = APIRouter(prefix="/api/shops", tags=["shops"], dependencies=[Depends(get_current_user)])


def _out(db: Session, s: Shop) -> ShopOut:
    out = ShopOut.model_validate(s)
    out.watched_products = db.scalar(select(func.count(ProductWatchlist.id)).where(ProductWatchlist.shop_id == s.id))
    return out


def _check_unique(db: Session, name: str, exclude_id: int | None = None):
    other = db.scalar(select(Shop).where(func.lower(Shop.name) == name.lower()))
    if other and other.id != exclude_id:
        raise conflict("Er is al een winkel met deze naam.")


def _check_status(body: ShopIn, current: ConnectionStatus | None = None):
    """'active' and 'error' are set by the scanner after a real scan, never by hand."""
    if body.connection_status in (ConnectionStatus.active, ConnectionStatus.error) and body.connection_status != current:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Deze status zet de app zelf na een echte controle.")


@router.get("", response_model=list[ShopOut])
def list_shops(db: Session = Depends(get_db)):
    shops = db.scalars(select(Shop).where(without_demo(db, Shop)).options(selectinload(Shop.restrictions)).order_by(Shop.name)).all()
    return [_out(db, s) for s in shops]


@router.post("/known", dependencies=[Depends(require_platform_admin)])
def add_known(db: Session = Depends(get_db)) -> dict:
    return {"added": add_known_shops(db)}


@router.post("", response_model=ShopOut, status_code=201, dependencies=[Depends(require_platform_admin)])
def create_shop(body: ShopIn, db: Session = Depends(get_db)):
    _check_unique(db, body.name)
    _check_status(body)
    s = Shop(**{**body.model_dump(), "website": str(body.website)})
    db.add(s)
    db.commit()
    return _out(db, s)


@router.put("/{shop_id}", response_model=ShopOut, dependencies=[Depends(require_platform_admin)])
def update_shop(shop_id: int, body: ShopIn, db: Session = Depends(get_db)):
    s = get_or_404(db, Shop, shop_id, "Winkel")
    _check_unique(db, body.name, s.id)
    _check_status(body, s.connection_status)
    for k, v in {**body.model_dump(), "website": str(body.website)}.items():
        setattr(s, k, v)
    db.commit()
    return _out(db, s)


@router.delete("/{shop_id}", status_code=204, dependencies=[Depends(require_platform_admin)])
def delete_shop(shop_id: int, db: Session = Depends(get_db)):
    s = get_or_404(db, Shop, shop_id, "Winkel")
    if _in_use(db, StockSnapshot.shop_id, s.id):
        raise conflict("Deze winkel heeft al een geschiedenis. Pauzeer hem in plaats van verwijderen.")
    if _in_use(db, PurchasePreparation.shop_id, s.id) or _in_use(db, AcquisitionPlanLine.shop_id, s.id):
        raise conflict("Deze winkel hoort bij aankopen of plannen. Pauzeer hem in plaats van verwijderen.")
    db.delete(s)
    db.commit()
    return Response(status_code=204)


@router.post("/{shop_id}/restrictions", response_model=RestrictionOut, status_code=201, dependencies=[Depends(require_platform_admin)])
def add_restriction(shop_id: int, body: RestrictionIn, db: Session = Depends(get_db)):
    get_or_404(db, Shop, shop_id, "Winkel")
    data = body.model_dump()
    data["source_url"] = str(body.source_url) if body.source_url else None
    r = ShopRestriction(shop_id=shop_id, **data)
    db.add(r)
    db.commit()
    return r


@router.delete("/{shop_id}/restrictions/{restriction_id}", status_code=204, dependencies=[Depends(require_platform_admin)])
def delete_restriction(shop_id: int, restriction_id: int, db: Session = Depends(get_db)):
    r = get_or_404(db, ShopRestriction, restriction_id, "Regel")
    if r.shop_id != shop_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Regel niet gevonden.")
    db.delete(r)
    db.commit()
    return Response(status_code=204)
