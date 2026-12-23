from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.common import conflict, get_or_404, may_edit, require_edit
from app.api.deps import get_current_user
from app.database.tenancy import without_demo
from app.database.session import get_db
from app.models import PokemonSet, Product, User
from app.schemas.catalog import SetIn, SetOut
from app.services.releases import ensure_schedule

router = APIRouter(prefix="/api/sets", tags=["sets"], dependencies=[Depends(get_current_user)])


def _out(db: Session, s: PokemonSet, user: User) -> SetOut:
    out = SetOut.model_validate(s)
    out.own, out.editable = s.workspace_id is not None, may_edit(user, s)
    out.product_count = db.scalar(select(func.count(Product.id)).where(Product.set_id == s.id))
    out.monitored_count = db.scalar(select(func.count(Product.id)).where(Product.set_id == s.id, Product.is_monitored))
    return out


def _check_unique(db: Session, body: SetIn, exclude_id: int | None = None) -> None:
    q = select(PokemonSet).where(PokemonSet.code == body.code, PokemonSet.language == body.language)
    existing = db.scalar(q)
    if existing and existing.id != exclude_id:
        raise conflict(f"De set {existing.name} heeft al code {body.code} in taal {body.language}.")


@router.get("", response_model=list[SetOut])
def list_sets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sets = db.scalars(select(PokemonSet).where(without_demo(db, PokemonSet)).options(selectinload(PokemonSet.schedule))
                      .order_by(PokemonSet.release_date.desc().nulls_first(), PokemonSet.name)).all()
    return [_out(db, s, user) for s in sets]


@router.get("/{set_id}", response_model=SetOut)
def get_set(set_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _out(db, get_or_404(db, PokemonSet, set_id, "Set"), user)


@router.post("", response_model=SetOut, status_code=201)
def create_set(body: SetIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _check_unique(db, body)
    s = PokemonSet(**body.model_dump())
    db.add(s)
    db.flush()
    ensure_schedule(db, s)
    db.commit()
    return _out(db, s, user)


@router.put("/{set_id}", response_model=SetOut)
def update_set(set_id: int, body: SetIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = get_or_404(db, PokemonSet, set_id, "Set")
    require_edit(user, s)
    _check_unique(db, body, exclude_id=s.id)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    ensure_schedule(db, s)
    db.commit()
    return _out(db, s, user)


@router.delete("/{set_id}", status_code=204)
def delete_set(set_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = get_or_404(db, PokemonSet, set_id, "Set")
    require_edit(user, s)
    if db.scalar(select(func.count(Product.id)).where(Product.set_id == s.id)):
        raise conflict("Er zitten nog producten in deze set. Verplaats of verwijder die eerst.")
    db.delete(s)
    db.commit()
    return Response(status_code=204)
