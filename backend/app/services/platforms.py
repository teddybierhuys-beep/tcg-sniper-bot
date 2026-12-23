"""Sales platforms per business and what selling on each one costs."""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SalesPlatform, UserSettings

# Rough starting values (December 2026). Platforms change their fees: every business corrects
# these from its own payout statements on the Platforms page.
DEFAULTS = [
    {"key": "whatnot", "name": "Whatnot", "commission_pct": 8, "payment_pct": 2.9, "fixed_fee_cents": 30,
     "notes": "8% commissie + 2,9% en € 0,30 betaalkosten per bestelling. Controleer je eigen uitbetalingsoverzicht."},
    {"key": "cardmarket", "name": "Cardmarket", "commission_pct": 5, "payment_pct": 0, "fixed_fee_cents": 0,
     "notes": "Rond 5% commissie; verzending via Trustee kost iets extra. Controleer de actuele Cardmarket-voorwaarden."},
    {"key": "ebay", "name": "eBay", "commission_pct": 0, "payment_pct": 0, "fixed_fee_cents": 0,
     "notes": "Particulier: in veel categorieën 0%. Zakelijk: rond 5 tot 7% plus betaalkosten. Vul je eigen tarief in."},
    {"key": "vinted", "name": "Vinted", "commission_pct": 0, "payment_pct": 0, "fixed_fee_cents": 0,
     "notes": "De koper betaalt de kopersbescherming; de verkoper meestal niets."},
    {"key": "own_shop", "name": "Eigen webshop", "commission_pct": 0, "payment_pct": 0, "fixed_fee_cents": 0,
     "notes": "Vul de kosten van je betaalprovider en webshop-abonnement per verkoop in."},
]


def ensure_platforms(db: Session) -> list[SalesPlatform]:
    """The business's platforms; on first use the defaults are added. Needs a scoped session."""
    rows = db.scalars(select(SalesPlatform).order_by(SalesPlatform.sort_order, SalesPlatform.id)).all()
    if rows:
        return list(rows)
    settings = db.scalar(select(UserSettings))   # keep Whatnot fees the business already set
    for i, d in enumerate(DEFAULTS):
        d = dict(d)
        if d["key"] == "whatnot" and settings is not None:
            d.update(commission_pct=settings.whatnot_commission_pct, payment_pct=settings.whatnot_processing_pct,
                     fixed_fee_cents=settings.whatnot_processing_fixed_cents)
        db.add(SalesPlatform(sort_order=i, **d))
    db.flush()
    return list(db.scalars(select(SalesPlatform).order_by(SalesPlatform.sort_order, SalesPlatform.id)).all())


def _pct(amount_cents: int, pct) -> Decimal:
    return Decimal(amount_cents) * Decimal(str(pct)) / Decimal(100)


def fees_cents(p: SalesPlatform, price_cents: int, shipping_charged_cents: int = 0) -> int:
    commission = _pct(price_cents, p.commission_pct)
    if p.commission_cap_cents is not None:
        commission = min(commission, Decimal(p.commission_cap_cents))
    payment = _pct(price_cents + shipping_charged_cents, p.payment_pct)
    total = commission + payment + Decimal(p.fixed_fee_cents if price_cents else 0)
    return int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def compare(platforms: list[SalesPlatform], price_cents: int, *, cost_cents: int | None = None,
            shipping_charged_cents: int = 0, shipping_cost_cents: int = 0, packaging_cents: int = 0,
            prices: dict[str, int] | None = None) -> list[dict]:
    """What you keep per platform for one sale, best first."""
    out = []
    for p in platforms:
        if not p.enabled:
            continue
        price = (prices or {}).get(p.key, price_cents)
        fee = fees_cents(p, price, shipping_charged_cents)
        net = price + shipping_charged_cents - fee - shipping_cost_cents - packaging_cents
        out.append({"key": p.key, "name": p.name, "price_cents": price, "fees_cents": fee, "net_cents": net,
                    "profit_cents": None if cost_cents is None else net - cost_cents,
                    "fee_pct_of_price": round(fee * 100 / price, 1) if price else 0})
    out.sort(key=lambda r: r["net_cents"], reverse=True)
    return out
