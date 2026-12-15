"""Net profit maths. Pure functions, all money in cents, no hidden assumptions:
every input is passed in explicitly and returned in the result."""
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass
class ProfitInput:
    purchase_price_cents: int
    resale_price_cents: int
    quantity: int = 1
    inbound_shipping_cents: int = 0        # total for the whole purchase
    marketplace_fee_pct: float = 0
    payment_fee_pct: float = 0
    payment_fee_fixed_cents: int = 0       # per sale
    outbound_shipping_cents: int = 0       # per sale
    packaging_cents: int = 0               # per sale
    other_costs_cents: int = 0             # total
    tax_pct: float = 0                     # simple assumption: % of positive profit


def _c(x: Decimal) -> int:
    return int(x.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate(i: ProfitInput) -> dict:
    q = Decimal(max(i.quantity, 1))
    fee = Decimal(str(i.marketplace_fee_pct)) / 100
    pay = Decimal(str(i.payment_fee_pct)) / 100
    purchase_total = Decimal(i.purchase_price_cents) * q + i.inbound_shipping_cents
    gross = Decimal(i.resale_price_cents) * q
    marketplace_fees = gross * fee
    payment_fees = gross * pay + Decimal(i.payment_fee_fixed_cents) * q
    shipping = Decimal(i.outbound_shipping_cents) * q
    packaging = Decimal(i.packaging_cents) * q
    selling_costs = marketplace_fees + payment_fees + shipping + packaging + i.other_costs_cents
    before_tax = gross - purchase_total - selling_costs
    tax = before_tax * Decimal(str(i.tax_pct)) / 100 if before_tax > 0 else Decimal(0)
    net = before_tax - tax
    # Break-even: resale price per unit at which net profit is exactly zero.
    per_unit_fixed = (purchase_total + i.other_costs_cents) / q + i.payment_fee_fixed_cents + i.outbound_shipping_cents + i.packaging_cents
    keep = 1 - fee - pay
    break_even = per_unit_fixed / keep if keep > 0 else None
    return {
        "inputs": asdict(i),
        "total_purchase_cost_cents": _c(purchase_total),
        "gross_revenue_cents": _c(gross),
        "marketplace_fees_cents": _c(marketplace_fees),
        "payment_fees_cents": _c(payment_fees),
        "outbound_shipping_cents": _c(shipping),
        "packaging_cents": _c(packaging),
        "other_costs_cents": i.other_costs_cents,
        "total_selling_costs_cents": _c(selling_costs),
        "profit_before_tax_cents": _c(before_tax),
        "tax_cents": _c(tax),
        "net_profit_cents": _c(net),
        "net_profit_per_unit_cents": _c(net / q),
        "margin_pct": float(round(net / gross * 100, 2)) if gross else None,
        "roi_pct": float(round(net / purchase_total * 100, 2)) if purchase_total else None,
        "break_even_resale_cents": _c(break_even) if break_even is not None else None,
    }
