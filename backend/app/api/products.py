from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.common import check_shop_url, conflict, get_or_404, may_edit, require_edit
from app.api.deps import get_current_user, require_platform_admin
from app.database.tenancy import without_demo
from app.database.session import get_db
from app.database.tenancy import scoped
from app.models import (
    PLAN_FIELDS, DealRecord, PokemonSet, PriceHistory, PriceKind, Product, ProductCategory, ProductIdentifier, ProductWatchlist, PurchaseHistory,
    PurchasePreparation, ScannerLog, ScanResult, Shop, StockSnapshot, User,
)
from app.schemas.catalog import (
    CategoryIn, CategoryOut, IdentifierIn, IdentifierOut, ManualCheckIn, MatchIn, ProductIn, ProductOut,
    ProductPatch, WatchlistIn, WatchlistOut,
)
from app.services import plans, product_search
from app.services.overview import latest_snapshots
from app.services.matching import MatchCandidate, match_product, normalize_code, normalize_gtin

router = APIRouter(prefix="/api", tags=["products"], dependencies=[Depends(get_current_user)])


# ---------- helpers ----------
def _last_check(db: Session, product_id: int, shop_id: int) -> dict | None:
    snap = db.scalar(select(StockSnapshot).where(StockSnapshot.product_id == product_id, StockSnapshot.shop_id == shop_id)
                     .order_by(StockSnapshot.observed_at.desc()).limit(1))
    if snap is None:
        return None
    return _check_out(snap)


def _check_out(snap: StockSnapshot) -> dict:
    return {"observed_at": snap.observed_at, "stock_status": snap.stock_status.value,
            "price_cents": snap.price_cents, "source": snap.source, "is_demo": snap.is_demo}


def _watch_out(db: Session, w: ProductWatchlist, checks: dict | None = None) -> WatchlistOut:
    return WatchlistOut(id=w.id, product_id=w.product_id, shop_id=w.shop_id, shop_name=w.shop.name,
                        shop_monitoring_method=w.shop.monitoring_method, product_url=w.product_url,
                        is_active=w.is_active, max_per_order=w.max_per_order, notes=w.notes,
                        last_check=_last_check(db, w.product_id, w.shop_id) if checks is None
                        else checks.get((w.product_id, w.shop_id)))


def _out(db: Session, p: Product, user: User, checks: dict | None = None) -> ProductOut:
    """checks: the latest check per (product, shop), when a whole list is shown."""
    out = ProductOut.model_validate(p, from_attributes=True)
    out.editable = may_edit(user, p)
    out.own = p.workspace_id is not None
    out.set_name = p.set.name if p.set else None
    out.set_code = p.set.code if p.set else None
    out.category_name = p.category.name if p.category else None
    out.ean = next((i.value for i in p.identifiers if i.kind == "gtin" and i.shop_id is None), None)
    out.product_code = next((i.value for i in p.identifiers if i.kind == "product_code" and i.shop_id is None), None)
    out.identifiers = [IdentifierOut.model_validate(i) for i in p.identifiers]
    out.watchlists = [_watch_out(db, w, checks) for w in p.watchlists]
    return out


def _clean_identifier(kind: str, value: str) -> str:
    if kind == "gtin":
        norm = normalize_gtin(value)
        if norm is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                f"{value} is geen geldige EAN. Kijk of alle cijfers kloppen.")
        return norm
    if kind == "product_code":
        return normalize_code(value)
    return value.strip()


def _ensure_identifier_free(db: Session, kind: str, value: str, shop_id: int | None, product_id: int | None) -> None:
    other = db.scalar(select(ProductIdentifier).where(
        ProductIdentifier.kind == kind, ProductIdentifier.value == value,
        ProductIdentifier.shop_id.is_(None) if shop_id is None else ProductIdentifier.shop_id == shop_id))
    if other and other.product_id != product_id:
        raise conflict(f"Deze {'EAN' if kind == 'gtin' else 'code'} hoort al bij {other.product.name}.")


def _set_main_identifier(db: Session, p: Product, kind: str, raw: str | None) -> None:
    current = next((i for i in p.identifiers if i.kind == kind and i.shop_id is None), None)
    if not raw:
        if current:
            p.identifiers.remove(current)
        return
    value = _clean_identifier(kind, raw)
    _ensure_identifier_free(db, kind, value, None, p.id)
    if current:
        current.value = value
    else:
        p.identifiers.append(ProductIdentifier(kind=kind, value=value, verified=True))


def _apply(db: Session, p: Product, body: ProductIn) -> None:
    if body.set_id is not None:
        get_or_404(db, PokemonSet, body.set_id, "Set")
    if body.category_id is not None:
        get_or_404(db, ProductCategory, body.category_id, "Producttype")
    dup = db.scalar(select(Product).where(Product.set_id == body.set_id, Product.name == body.name,
                                          Product.language == body.language))
    if dup and dup.id != p.id:
        raise conflict("Dit product staat al in deze set, in dezelfde taal.")
    data = body.model_dump(exclude={"ean", "product_code"})
    data["image_url"] = str(body.image_url) if body.image_url else None
    for k, v in data.items():
        setattr(p, k, v)
    _set_main_identifier(db, p, "gtin", body.ean)
    _set_main_identifier(db, p, "product_code", body.product_code)


def _load(db: Session, product_id: int) -> Product:
    p = db.scalar(select(Product).where(Product.id == product_id).options(
        selectinload(Product.identifiers), selectinload(Product.watchlists).selectinload(ProductWatchlist.shop),
        selectinload(Product.set), selectinload(Product.category)))
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product niet gevonden.")
    return p


# ---------- categories ----------
@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(ProductCategory).order_by(ProductCategory.is_builtin.desc(), ProductCategory.name)).all()


@router.post("/categories", response_model=CategoryOut, status_code=201, dependencies=[Depends(require_platform_admin)])
def create_category(body: CategoryIn, db: Session = Depends(get_db)):
    if db.scalar(select(ProductCategory).where(func.lower(ProductCategory.name) == body.name.lower())):
        raise conflict("Dit producttype bestaat al.")
    c = ProductCategory(name=body.name, is_builtin=False)
    db.add(c)
    db.commit()
    return c


@router.delete("/categories/{category_id}", status_code=204, dependencies=[Depends(require_platform_admin)])
def delete_category(category_id: int, db: Session = Depends(get_db)):
    c = get_or_404(db, ProductCategory, category_id, "Producttype")
    if c.is_builtin:
        raise conflict("Standaardtypes kun je niet verwijderen.")
    if db.scalar(select(func.count(Product.id)).where(Product.category_id == c.id)):
        raise conflict("Er zijn nog producten met dit type.")
    db.delete(c)
    db.commit()
    return Response(status_code=204)


# ---------- products ----------
@router.get("/products", response_model=list[ProductOut])
def list_products(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    q: str | None = Query(default=None, max_length=100),
    set_id: int | None = None,
    category_id: int | None = None,
    language: str | None = Query(default=None, max_length=8),
    monitored: bool | None = None,
):
    stmt = select(Product).options(
        selectinload(Product.identifiers), selectinload(Product.watchlists).selectinload(ProductWatchlist.shop),
        selectinload(Product.set), selectinload(Product.category))
    stmt = stmt.where(without_demo(db, Product))
    rank: dict[int, int] = {}
    if q:   # exact text first, then what the description could mean, best first
        like = f"%{q}%"
        rank = {h.item.id: i for i, h in enumerate(product_search.search(db, q, include_pages=False).products)}
        stmt = stmt.where(or_(Product.name.ilike(like), Product.id.in_(rank),
                              Product.identifiers.any(ProductIdentifier.value.ilike(like))))
    if set_id is not None:
        stmt = stmt.where(Product.set_id == set_id)
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if language:
        stmt = stmt.where(Product.language == language.upper())
    if monitored is not None:
        stmt = stmt.where(Product.is_monitored == monitored)
    stmt = stmt.order_by(Product.priority, Product.name)
    checks = {(s.product_id, s.shop_id): _check_out(s) for s in latest_snapshots(db)}
    found = db.scalars(stmt).all()
    if q:
        found = sorted(found, key=lambda p: -1 if q.lower() in p.name.lower() else rank.get(p.id, -1))
    return [_out(db, p, user, checks) for p in found]


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _out(db, _load(db, product_id), user)


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(body: ProductIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """A product added by the app owner is shared; one added by a customer is only visible to them."""
    p = Product(name=body.name, language=body.language)
    _apply(db, p, body)
    db.add(p)
    db.commit()
    return _out(db, _load(db, p.id), user)


@router.put("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, body: ProductIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    """For a shared product, a customer only changes their own targets, quantities and notes."""
    p = _load(db, product_id)
    if may_edit(user, p):
        _apply(db, p, body)
    else:
        for k in PLAN_FIELDS:
            setattr(p, k, getattr(body, k))
    db.commit()
    return _out(db, _load(db, p.id), user)


@router.patch("/products/{product_id}", response_model=ProductOut)
def patch_product(product_id: int, body: ProductPatch, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    p = _load(db, product_id)
    changes = body.model_dump(exclude_unset=True)
    if not set(changes) <= set(PLAN_FIELDS):
        require_edit(user, p)
    for k, v in changes.items():
        if v is None and k not in PLAN_FIELDS:
            continue   # a switch is on or off, never empty
        setattr(p, k, v)
    if p.target_price_cents is not None and p.max_price_cents is not None and p.max_price_cents < p.target_price_cents:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "De maximumprijs kan niet lager zijn dan de doelprijs.")
    db.commit()
    return _out(db, _load(db, p.id), user)


def _in_use(db: Session, column, value: int) -> bool:
    """Is this product or shop part of any business's records? (looks across all businesses)"""
    with scoped(db, None):
        return db.scalar(select(column.class_.id).where(column == value).limit(1)) is not None


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = get_or_404(db, Product, product_id, "Product")
    require_edit(user, p)
    if any(_in_use(db, c, p.id) for c in (StockSnapshot.product_id, PriceHistory.product_id)):
        raise conflict("Dit product heeft al een geschiedenis. Zet volgen uit in plaats van verwijderen, dan blijft die bewaard.")
    if any(_in_use(db, c, p.id) for c in (PurchaseHistory.product_id, PurchasePreparation.product_id,
                                          DealRecord.product_id)):
        raise conflict("Dit product hoort bij aankopen of beslissingen. Zet volgen uit in plaats van verwijderen.")
    db.delete(p)
    db.commit()
    return Response(status_code=204)


@router.post("/products/match")
def match(body: MatchIn, db: Session = Depends(get_db)) -> list[dict]:
    return [r.__dict__ for r in match_product(db, MatchCandidate(**body.model_dump()))]


# ---------- extra identifiers (e.g. shop SKUs) ----------
@router.post("/products/{product_id}/identifiers", response_model=IdentifierOut, status_code=201)
def add_identifier(product_id: int, body: IdentifierIn, db: Session = Depends(get_db)):
    p = get_or_404(db, Product, product_id, "Product")
    if body.shop_id is not None:
        get_or_404(db, Shop, body.shop_id, "Winkel")
    value = _clean_identifier(body.kind, body.value)
    _ensure_identifier_free(db, body.kind, value, body.shop_id, p.id)
    if db.scalar(select(ProductIdentifier).where(ProductIdentifier.product_id == p.id, ProductIdentifier.kind == body.kind,
                                                 ProductIdentifier.value == value)):
        raise conflict("Dit nummer is al gekoppeld.")
    ident = ProductIdentifier(product_id=p.id, kind=body.kind, value=value, shop_id=body.shop_id, verified=body.verified)
    db.add(ident)
    db.commit()
    return ident


@router.delete("/products/{product_id}/identifiers/{identifier_id}", status_code=204)
def delete_identifier(product_id: int, identifier_id: int, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    ident = get_or_404(db, ProductIdentifier, identifier_id, "Nummer")
    if ident.product_id != product_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nummer niet gevonden.")
    require_edit(user, ident)
    db.delete(ident)
    db.commit()
    return Response(status_code=204)


# ---------- watchlists (which shops to watch, with product links) ----------
def _check_watch_room(db: Session, user: User) -> None:
    active = db.scalar(select(func.count(ProductWatchlist.id)).where(ProductWatchlist.is_active)) or 0
    plans.check_room(user.workspace, "watches", active)


def _follow(user: User, product: Product) -> None:
    """The scanner only looks at products that are being monitored. A customer has no separate switch
    for that on a shared product: following it at a shop is enough."""
    if not user.workspace.is_platform:
        product.is_monitored = True


@router.post("/products/{product_id}/watchlists", response_model=WatchlistOut, status_code=201)
def add_watchlist(product_id: int, body: WatchlistIn, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    product = get_or_404(db, Product, product_id, "Product")
    check_shop_url(get_or_404(db, Shop, body.shop_id, "Winkel"), str(body.product_url) if body.product_url else None)
    if db.scalar(select(ProductWatchlist).where(ProductWatchlist.product_id == product_id,
                                                ProductWatchlist.shop_id == body.shop_id)):
        raise conflict("Deze winkel is al aan dit product gekoppeld.")
    if body.is_active:
        _check_watch_room(db, user)
        _follow(user, product)
    data = body.model_dump()
    data["product_url"] = str(body.product_url) if body.product_url else None
    w = ProductWatchlist(product_id=product_id, **data)
    db.add(w)
    db.commit()
    db.refresh(w)
    return _watch_out(db, w)


@router.put("/watchlists/{watch_id}", response_model=WatchlistOut)
def update_watchlist(watch_id: int, body: WatchlistIn, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    w = get_or_404(db, ProductWatchlist, watch_id, "Winkelkoppeling")
    if body.is_active and not w.is_active:
        _check_watch_room(db, user)
    if body.shop_id != w.shop_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "De winkel kun je niet wijzigen. Haal de koppeling weg en voeg een nieuwe toe.")
    check_shop_url(w.shop, str(body.product_url) if body.product_url else None)
    if body.is_active:
        _follow(user, w.product)
    data = body.model_dump(exclude={"shop_id"})
    data["product_url"] = str(body.product_url) if body.product_url else None
    if data["product_url"] != w.product_url:
        w.last_checked_at = None   # another page: check it at the first opportunity
    for k, v in data.items():
        setattr(w, k, v)
    db.commit()
    return _watch_out(db, w)


@router.delete("/watchlists/{watch_id}", status_code=204)
def delete_watchlist(watch_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, ProductWatchlist, watch_id, "Winkelkoppeling"))
    db.commit()
    return Response(status_code=204)


@router.post("/watchlists/{watch_id}/manual-check", response_model=WatchlistOut, status_code=201)
def manual_check(watch_id: int, body: ManualCheckIn, db: Session = Depends(get_db)):
    """Record what the user saw on the shop's product page. Stored with source='manual'."""
    w = get_or_404(db, ProductWatchlist, watch_id, "Winkelkoppeling")
    now = datetime.now(timezone.utc)
    db.add(StockSnapshot(product_id=w.product_id, shop_id=w.shop_id, observed_at=now, stock_status=body.stock_status,
                         quantity=body.quantity, price_cents=body.price_cents, product_url=w.product_url,
                         source="manual"))
    if body.price_cents is not None:
        db.add(PriceHistory(product_id=w.product_id, shop_id=w.shop_id, kind=PriceKind.retail,
                            price_cents=body.price_cents, source="manual", observed_at=now))
    db.add(ScannerLog(shop_id=w.shop_id, product_id=w.product_id, started_at=now, finished_at=now,
                      result=ScanResult.success, message="Zelf gecontroleerd" + (f": {body.note}" if body.note else "")))
    db.commit()
    return _watch_out(db, w)
