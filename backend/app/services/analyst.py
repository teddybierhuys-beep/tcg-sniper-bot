"""AI Analyst (optional).

Builds a "data brief" from the database only (opportunities, market data, inventory, budget,
restock and saturation analysis) and asks Claude to answer the user's question using that
brief alone, citing the brief's sections. Without ANTHROPIC_API_KEY the page still shows the
brief, so you can see exactly what would be sent. No personal data, passwords or keys are included.
"""
import json
import logging
from datetime import datetime, timezone

import anthropic
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.bootstrap import get_or_create_settings
from app.services.intelligence import restock_overview, saturation_overview
from app.services.inventory import inventory
from app.services.purchasing import budget_status
from app.services.scoring import evaluate_all

log = logging.getLogger(__name__)

SYSTEM = """You are the analyst inside LootTracker, a tool for buying and reselling sealed Pokémon TCG products in the Netherlands/EU.

Answer the user's question using ONLY the DATA BRIEF in the user message. Rules:
- Every number you mention must come from the brief. Cite where it comes from in square brackets, e.g. [opportunities: product 12] or [inventory.summary].
- If the brief doesn't contain what is needed, say so plainly and say which data the user could add (e.g. completed sales, listing counts, stock checks). Never invent prices, stock or sales.
- Asking prices are not market value; only completed sales are. Items marked "is_demo": true are fictional demo data: say so if you use them.
- Restock patterns and saturation levels are patterns from limited data, not certainties; say how much data they rest on.
- Never suggest bypassing purchase limits, queues, CAPTCHAs or shop rules, using multiple accounts, or automated ordering. The user always buys manually.
- Tax treatment depends on the user's own situation; don't give tax advice.
- Be concise and practical. Use short paragraphs or a short list. Answer in the language of the question."""


def configured() -> bool:
    return bool(get_settings().anthropic_api_key)


def _compact_opportunity(e: dict) -> dict:
    normal = e["scenarios"]["normal"] if e["scenarios"] else None
    sales = e["market"]["completed_sales"]
    return {"product_id": e["product_id"], "product": e["product"], "language": e["language"], "score": e["score"],
            "status": e["status"], "is_demo": e["is_demo"],
            "buy": e["purchase"] and {k: e["purchase"][k] for k in ("price_cents", "shop", "actual", "basis")},
            "resale_basis": e["scenarios"]["basis"] if e["scenarios"] else None,
            "normal_net_profit_per_unit_cents": normal["net_profit_per_unit_cents"] if normal else None,
            "roi_pct": normal["roi_pct"] if normal else None,
            "completed_sales_30d": sales and {k: sales[k] for k in ("count", "median_cents", "volatility_pct")},
            "notes": e["notes"]}


def build_brief(db: Session) -> dict:
    settings = get_or_create_settings(db)
    inv = inventory(db, settings)
    restocks = [r for r in restock_overview(db) if r["restock_count"] > 0][:25]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "money_unit": "euro cents",
        "settings": {"marketplace_fee_pct": float(settings.marketplace_fee_pct), "payment_fee_pct": float(settings.payment_fee_pct),
                     "outbound_shipping_cents": settings.outbound_shipping_cents, "packaging_cents": settings.packaging_cents,
                     "tax_assumption_pct": float(settings.tax_pct), "min_profit_cents": settings.min_profit_cents,
                     "min_margin_pct": float(settings.min_margin_pct), "min_roi_pct": float(settings.min_roi_pct)},
        "budget": budget_status(db, settings),
        "opportunities": [_compact_opportunity(e) for e in evaluate_all(db, settings)][:30],
        "inventory": {"summary": inv["summary"],
                      "on_hand": [{k: lot[k] for k in ("product", "language", "remaining", "unit_cost_cents", "unit_value_cents",
                                                       "value_basis", "unrealized_profit_cents", "ordered_at", "is_demo")}
                                  for lot in inv["lots"] if lot["remaining"] > 0][:30]},
        "saturation": [{k: s[k] for k in ("product", "language", "level", "reasons", "weeks_of_supply", "listing_trend_pct",
                                          "sales_last_14d", "own_units", "is_demo")}
                       for s in saturation_overview(db) if s["level"] != "unknown"][:30],
        "restocks": [{k: r[k] for k in ("product", "shop", "restock_count", "last_restock_at", "avg_days_between_restocks",
                                        "typical_weekday", "typical_hour", "confidence", "observations", "is_demo")}
                     for r in restocks],
    }


class AnalystError(Exception):
    pass


def ask(db: Session, question: str, client: anthropic.Anthropic | None = None) -> dict:
    cfg = get_settings()
    if not cfg.anthropic_api_key and client is None:
        raise AnalystError("De AI-analist staat uit: ANTHROPIC_API_KEY is niet ingesteld.")
    brief = build_brief(db)
    client = client or anthropic.Anthropic(api_key=cfg.anthropic_api_key)
    content = f"DATA BRIEF (JSON):\n{json.dumps(brief, ensure_ascii=False, sort_keys=True)}\n\nQUESTION:\n{question}"
    try:
        response = client.beta.messages.create(
            model=cfg.analyst_model,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
        )
    except anthropic.AuthenticationError as e:
        raise AnalystError("De AI-analist kan niet inloggen. De beheerder moet ANTHROPIC_API_KEY controleren.") from e
    except anthropic.RateLimitError as e:
        raise AnalystError("De AI-analist is even te druk. Probeer het over een minuut opnieuw.") from e
    except anthropic.APIStatusError as e:
        raise AnalystError(f"De AI-analist gaf een fout ({e.status_code}). Probeer het later opnieuw.") from e
    except anthropic.APIConnectionError as e:
        raise AnalystError("De AI-analist is niet bereikbaar. Probeer het later opnieuw.") from e
    if response.stop_reason == "refusal":
        return {"answer": "De AI-analist wilde deze vraag niet beantwoorden.", "model": response.model, "brief": brief,
                "refused": True}
    answer = "".join(b.text for b in response.content if b.type == "text").strip()
    if response.stop_reason == "max_tokens":
        answer += "\n\n(Het antwoord was te lang en is afgekapt.)"
    return {"answer": answer, "model": response.model, "brief": brief, "refused": False,
            "usage": {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}}
