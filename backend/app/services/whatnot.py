"""Whatnot profit maths. Pure functions, money in euro cents.

Whatnot charges the seller (see whatnot.com/seller/fees, checked 2026-12):
- a commission on the item price (default 8%; lower for high-volume sellers), and
- payment processing on the order total (default 2.9%) plus a fixed amount per order (default €0.30).
The buyer pays shipping, so it is left out here. All rates are editable in Settings because
they differ per category and change over time: the seller's own payout statement is the truth.
"""
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal


@dataclass
class WhatnotFees:
    commission_pct: float = 8
    processing_pct: float = 2.9
    processing_fixed_cents: int = 30


def fees_from_settings(settings) -> WhatnotFees:
    return WhatnotFees(float(settings.whatnot_commission_pct), float(settings.whatnot_processing_pct),
                       int(settings.whatnot_processing_fixed_cents))


def _c(x: Decimal) -> int:
    return int(x.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def sale_fees(sale_price_cents: int, fees: WhatnotFees) -> int:
    """Total Whatnot fees for one sold item (one order)."""
    p = Decimal(sale_price_cents)
    return _c(p * Decimal(str(fees.commission_pct)) / 100 + p * Decimal(str(fees.processing_pct)) / 100
              + fees.processing_fixed_cents)


def calculate(buy_price_cents: int, sale_price_cents: int, fees: WhatnotFees, packaging_cents: int = 0) -> dict:
    """What one item earns when sold on Whatnot for sale_price_cents."""
    whatnot_fees = sale_fees(sale_price_cents, fees)
    payout = sale_price_cents - whatnot_fees
    profit = payout - packaging_cents - buy_price_cents
    keep = 1 - (Decimal(str(fees.commission_pct)) + Decimal(str(fees.processing_pct))) / 100
    break_even = None
    if keep > 0:
        needed = (Decimal(buy_price_cents) + packaging_cents + fees.processing_fixed_cents) / keep
        break_even = int(needed.quantize(Decimal("1"), rounding=ROUND_CEILING))
    return {
        "buy_price_cents": buy_price_cents, "sale_price_cents": sale_price_cents, "packaging_cents": packaging_cents,
        "whatnot_fees_cents": whatnot_fees, "payout_cents": payout, "profit_cents": profit,
        "margin_pct": round(profit / sale_price_cents * 100, 1) if sale_price_cents else None,
        "roi_pct": round(profit / buy_price_cents * 100, 1) if buy_price_cents else None,
        # The lowest price at which this item does not lose money: a safe minimum / starting bid.
        "break_even_cents": break_even,
        "fees": {"commission_pct": fees.commission_pct, "processing_pct": fees.processing_pct,
                 "processing_fixed_cents": fees.processing_fixed_cents},
    }
