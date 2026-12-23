from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database.tenancy import without_demo
from app.adapters.ebay_browse import EbayBrowseClient, EbayNotConfigured, ebay_configured
from app.api.common import get_or_404, may_edit, require_edit
from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.models import (
    MarketListingStats, MarketPriceKind, MarketSale, MatchConfidence, PriceHistory, PriceKind, Product, Shop, User,
)
from app.services.bootstrap import get_or_create_settings
from app.services.market import MarketData, market_overview
from app.services.market_refresh import refresh_from_ebay
from app.services.profit import ProfitInput, calculate
from app.services.scoring import evaluate, evaluate_all

router = APIRouter(prefix="/api", tags=["market"], dependencies=[Depends(get_current_user)])


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


class ObservationIn(BaseModel):
    source: Literal["cardmarket", "ebay", "vinted", "marktplaats", "other"]
    kind: MarketPriceKind
    price_cents: int = Field(ge=1, le=10_000_000)
    shipping_cents: int | None = Field(default=None, ge=0)
    currency: str = Field(default="EUR", pattern=r"^[A-Z]{3}$")
    condition: str | None = Field(default="sealed", max_length=40)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    url: HttpUrl | None = None
    observed_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=1000)


class ConfidenceIn(BaseModel):
    match_confidence: MatchConfidence


def _obs_out(r: MarketSale, user: User) -> dict:
    return {"id": r.id, "source": r.source, "kind": r.kind.value, "price_cents": r.price_cents,
            "shipping_cents": r.shipping_cents, "currency": r.currency, "condition": r.condition, "country": r.country,
            "url": r.url, "title": r.title, "match_confidence": r.match_confidence.value,
            "observed_at": _iso(r.observed_at), "notes": r.notes, "is_demo": r.is_demo, "editable": may_edit(user, r)}


# ---------- market intelligence ----------
@router.get("/market/sources")
def sources() -> dict:
    return {"ebay_browse_configured": ebay_configured(),
            "notes": {"cardmarket": "Geen koppeling mogelijk: vul prijzen zelf in",
                      "ebay_sold": "eBay deelt verkochte prijzen niet: vul ze zelf in",
                      "ebay_browse": "Vraagprijzen via eBay, zodra de koppeling is ingesteld"}}


@router.get("/market")
def market_list(db: Session = Depends(get_db), days: int = Query(default=30, ge=1, le=3650)) -> list[dict]:
    out, data = [], MarketData(db, days)
    for p in db.scalars(select(Product).where(without_demo(db, Product)).order_by(Product.priority, Product.name)).all():
        out.append({"product_id": p.id, "product": p.name, "language": p.language, "is_monitored": p.is_monitored,
                    "is_demo": p.is_demo, **market_overview(db, p.id, days, data=data)})
    return out


@router.get("/market/{product_id}")
def market_detail(product_id: int, db: Session = Depends(get_db), days: int = Query(default=30, ge=1, le=3650),
                  user: User = Depends(get_current_user)) -> dict:
    p = get_or_404(db, Product, product_id, "Product")
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.scalars(select(MarketSale).where(MarketSale.product_id == p.id, MarketSale.observed_at >= since)
                      .order_by(MarketSale.observed_at.desc()).limit(300)).all()
    return {"product_id": p.id, "product": p.name, "language": p.language, **market_overview(db, p.id, days),
            "observations": [_obs_out(r, user) for r in rows]}


@router.post("/market/{product_id}/observations", status_code=201)
def add_observation(product_id: int, body: ObservationIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)) -> dict:
    get_or_404(db, Product, product_id, "Product")
    data = body.model_dump()
    data["url"] = str(body.url) if body.url else None
    data["observed_at"] = body.observed_at or datetime.now(timezone.utc)
    if data["observed_at"] > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "De datum kan niet in de toekomst liggen.")
    row = MarketSale(product_id=product_id, match_confidence=MatchConfidence.verified, **data)
    db.add(row)
    db.commit()
    return _obs_out(row, user)


@router.patch("/market/observations/{obs_id}")
def set_confidence(obs_id: int, body: ConfidenceIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)) -> dict:
    row = get_or_404(db, MarketSale, obs_id, "Prijs")
    require_edit(user, row)
    row.match_confidence = body.match_confidence
    db.commit()
    return _obs_out(row, user)


@router.delete("/market/observations/{obs_id}", status_code=204)
def delete_observation(obs_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = get_or_404(db, MarketSale, obs_id, "Prijs")
    require_edit(user, row)
    db.delete(row)
    db.commit()
    return Response(status_code=204)


@router.post("/market/{product_id}/refresh")
@limiter.limit("10/minute")
def refresh(request: Request, product_id: int, db: Session = Depends(get_db)) -> dict:
    p = db.scalar(select(Product).where(Product.id == product_id).options(selectinload(Product.identifiers)))
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product niet gevonden.")
    try:
        client = EbayBrowseClient()
    except EbayNotConfigured as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    try:
        return refresh_from_ebay(db, p, client)
    except RuntimeError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    finally:
        client.close()


# ---------- price history ----------
@router.get("/prices/{product_id}")
def price_history(product_id: int, db: Session = Depends(get_db), days: int = Query(default=30, ge=1, le=3650),
                  shop_id: int | None = None, source: str | None = Query(default=None, max_length=40)) -> dict:
    p = get_or_404(db, Product, product_id, "Product")
    since = datetime.now(timezone.utc) - timedelta(days=days)
    retail_q = (select(PriceHistory, Shop.name).outerjoin(Shop, Shop.id == PriceHistory.shop_id)
                .where(PriceHistory.product_id == p.id, PriceHistory.observed_at >= since, PriceHistory.kind == PriceKind.retail))
    if shop_id is not None:
        retail_q = retail_q.where(PriceHistory.shop_id == shop_id)
    retail = db.execute(retail_q.order_by(PriceHistory.observed_at)).all()
    market_q = select(MarketSale).where(MarketSale.product_id == p.id, MarketSale.observed_at >= since,
                                        MarketSale.match_confidence == MatchConfidence.verified)
    if source:
        market_q = market_q.where(MarketSale.source == source)
    market = db.scalars(market_q.order_by(MarketSale.observed_at)).all()

    days_map: dict[str, dict] = defaultdict(lambda: {"sales": [], "asks": [], "retail": []})
    for ph, _ in retail:
        days_map[ph.observed_at.date().isoformat()]["retail"].append(ph.price_cents)
    for m in market:
        days_map[m.observed_at.date().isoformat()]["sales" if m.kind == MarketPriceKind.completed_sale else "asks"].append(m.price_cents)

    def med(v):
        s = sorted(v)
        n = len(s)
        return None if not n else (s[n // 2] if n % 2 else round((s[n // 2 - 1] + s[n // 2]) / 2))

    series = [{"date": d, "avg_sale_cents": round(sum(v["sales"]) / len(v["sales"])) if v["sales"] else None,
               "median_sale_cents": med(v["sales"]), "lowest_listing_cents": min(v["asks"]) if v["asks"] else None,
               "lowest_retail_cents": min(v["retail"]) if v["retail"] else None,
               "sales": len(v["sales"]), "listings": len(v["asks"]), "retail_observations": len(v["retail"])}
              for d, v in sorted(days_map.items())]
    all_times = [ph.observed_at for ph, _ in retail] + [m.observed_at for m in market]
    shops_seen = sorted({(ph.shop_id, name) for ph, name in retail if ph.shop_id}, key=lambda x: x[1] or "")
    return {
        "product_id": p.id, "product": p.name, "days": days, "series": series,
        "observations": {"retail": len(retail), "completed_sales": sum(1 for m in market if m.kind == MarketPriceKind.completed_sale),
                         "asking": sum(1 for m in market if m.kind == MarketPriceKind.asking)},
        "last_update": _iso(max(all_times)) if all_times else None,
        "shops": [{"id": i, "name": n} for i, n in shops_seen],
        "sources": sorted({m.source for m in market}),
        "includes_demo": any(ph.is_demo for ph, _ in retail) or any(m.is_demo for m in market),
    }


# ---------- profit ----------
class ProfitIn(BaseModel):
    purchase_price_cents: int = Field(ge=0, le=10_000_000)
    resale_price_cents: int = Field(ge=0, le=10_000_000)
    quantity: int = Field(default=1, ge=1, le=10_000)
    inbound_shipping_cents: int = Field(default=0, ge=0)
    marketplace_fee_pct: float = Field(default=0, ge=0, le=100)
    payment_fee_pct: float = Field(default=0, ge=0, le=100)
    payment_fee_fixed_cents: int = Field(default=0, ge=0)
    outbound_shipping_cents: int = Field(default=0, ge=0)
    packaging_cents: int = Field(default=0, ge=0)
    other_costs_cents: int = Field(default=0, ge=0)
    tax_pct: float = Field(default=0, ge=0, le=100)


class ScenarioIn(BaseModel):
    base: ProfitIn
    conservative_resale_cents: int = Field(ge=0)
    optimistic_resale_cents: int = Field(ge=0)


@router.post("/profit/calculate")
def profit_calculate(body: ProfitIn) -> dict:
    return calculate(ProfitInput(**body.model_dump()))


@router.post("/profit/scenarios")
def profit_scenarios(body: ScenarioIn) -> dict:
    base = body.base.model_dump()
    return {"conservative": calculate(ProfitInput(**{**base, "resale_price_cents": body.conservative_resale_cents})),
            "normal": calculate(ProfitInput(**base)),
            "optimistic": calculate(ProfitInput(**{**base, "resale_price_cents": body.optimistic_resale_cents}))}


# ---------- opportunities ----------
@router.get("/opportunities")
def opportunities(db: Session = Depends(get_db), monitored_only: bool = False) -> list[dict]:
    return evaluate_all(db, get_or_create_settings(db), monitored_only)


@router.get("/opportunities/{product_id}")
def opportunity(product_id: int, db: Session = Depends(get_db)) -> dict:
    return evaluate(db, get_or_404(db, Product, product_id, "Product"), get_or_create_settings(db))
