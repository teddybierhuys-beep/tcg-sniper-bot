from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.common import conflict, get_or_404
from app.api.deps import get_current_user, require_platform_admin
from app.database.session import get_db
from app.models import PokemonSet, Product
from app.schemas.catalog import SetIn, SetOut
from app.services.releases import ensure_schedule

router = APIRouter(prefix="/api/sets", tags=["sets"], dependencies=[Depends(get_current_user)])


def _out(db: Session, s: PokemonSet) -> SetOut:
    out = SetOut.model_validate(s)
    out.product_count = db.scalar(select(func.count(Product.id)).where(Product.set_id == s.id))
    out.monitored_count = db.scalar(select(func.count(Product.id)).where(Product.set_id == s.id, Product.is_monitored))
    return out


def _check_unique(db: Session, body: SetIn, exclude_id: int | None = None) -> None:
    q = select(PokemonSet).where(PokemonSet.code == body.code, PokemonSet.language == body.language)
    existing = db.scalar(q)
    if existing and existing.id != exclude_id:
        raise conflict(f"A set with code {body.code} in language {body.language} already exists ({existing.name})")


@router.get("", response_model=list[SetOut])
def list_sets(db: Session = Depends(get_db)):
    sets = db.scalars(select(PokemonSet).options(selectinload(PokemonSet.schedule))
                      .order_by(PokemonSet.release_date.desc().nulls_first(), PokemonSet.name)).all()
    return [_out(db, s) for s in sets]


@router.get("/{set_id}", response_model=SetOut)
def get_set(set_id: int, db: Session = Depends(get_db)):
    return _out(db, get_or_404(db, PokemonSet, set_id, "Set"))


@router.post("", response_model=SetOut, status_code=201)
def create_set(body: SetIn, db: Session = Depends(get_db)):
    _check_unique(db, body)
    s = PokemonSet(**body.model_dump())
    db.add(s)
    db.flush()
    ensure_schedule(db, s)
    db.commit()
    return _out(db, s)


@router.put("/{set_id}", response_model=SetOut, dependencies=[Depends(require_platform_admin)])
def update_set(set_id: int, body: SetIn, db: Session = Depends(get_db)):
    s = get_or_404(db, PokemonSet, set_id, "Set")
    _check_unique(db, body, exclude_id=s.id)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    ensure_schedule(db, s)
    db.commit()
    return _out(db, s)


@router.delete("/{set_id}", status_code=204, dependencies=[Depends(require_platform_admin)])
def delete_set(set_id: int, db: Session = Depends(get_db)):
    s = get_or_404(db, PokemonSet, set_id, "Set")
    if db.scalar(select(func.count(Product.id)).where(Product.set_id == s.id)):
        raise conflict("This set still has products. Move or delete them first.")
    db.delete(s)
    db.commit()
    return Response(status_code=204)
