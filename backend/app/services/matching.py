"""Product matching.

Order of trust (from the project brief):
  1. EAN / GTIN            -> exact match
  2. Official product code -> exact match
  3. Set code + exact product name (+ language) -> strong match
  4. Language and variant must agree; a mismatch is never treated as the same product.
Fuzzy name similarity is only ever returned as a *suggestion* that needs manual review.
"""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import PokemonSet, Product, ProductIdentifier


def normalize_gtin(raw: str) -> str | None:
    """Return the GTIN as a 14-digit string if the check digit is valid, else None.
    Accepts EAN-8, UPC-A (12), EAN-13 and GTIN-14, with or without spaces/dashes."""
    digits = re.sub(r"[\s-]", "", raw or "")
    if not digits.isdigit() or len(digits) not in (8, 12, 13, 14):
        return None
    padded = digits.zfill(14)
    body, check = padded[:-1], int(padded[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(body))
    return padded if (10 - total % 10) % 10 == check else None


def normalize_code(raw: str) -> str:
    return re.sub(r"[\s-]", "", raw or "").upper()


def normalize_name(raw: str) -> str:
    s = (raw or "").lower().replace("&", " and ")
    s = re.sub(r"pok[eé]mon( tcg)?", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


@dataclass
class MatchCandidate:
    gtin: str | None = None
    product_code: str | None = None
    set_code: str | None = None
    name: str | None = None
    language: str | None = None
    variant: str | None = None


@dataclass
class MatchResult:
    product_id: int
    product_name: str
    method: str            # gtin | product_code | set_and_name | fuzzy_name
    confidence: str        # exact | strong | suggestion
    score: float
    needs_review: bool
    reason: str


def _lang_ok(product: Product, cand: MatchCandidate) -> bool:
    return not cand.language or product.language.upper() == cand.language.upper()


def _variant_ok(product: Product, cand: MatchCandidate) -> bool:
    return (product.variant or "").strip().lower() == (cand.variant or "").strip().lower()


def match_product(db: Session, cand: MatchCandidate, suggestions: int = 3) -> list[MatchResult]:
    """Return matches, best first. Exact matches stop the search."""
    gtin = normalize_gtin(cand.gtin) if cand.gtin else None
    if gtin:
        ident = db.scalar(select(ProductIdentifier).where(ProductIdentifier.kind == "gtin",
                                                          ProductIdentifier.value == gtin))
        if ident:
            p = ident.product
            conflict = not _lang_ok(p, cand)
            return [MatchResult(p.id, p.name, "gtin", "exact", 1.0, conflict,
                                "EAN/GTIN matches" + (" but language differs: check manually" if conflict else ""))]

    if cand.product_code:
        ident = db.scalar(select(ProductIdentifier).where(ProductIdentifier.kind == "product_code",
                                                          ProductIdentifier.value == normalize_code(cand.product_code)))
        if ident:
            p = ident.product
            conflict = not _lang_ok(p, cand)
            return [MatchResult(p.id, p.name, "product_code", "exact", 1.0, conflict,
                                "Official product code matches" + (" but language differs" if conflict else ""))]

    products = db.scalars(select(Product).options(selectinload(Product.set))).all()
    if cand.set_code and cand.name:
        target = normalize_name(cand.name)
        for p in products:
            if (p.set and p.set.code.upper() == cand.set_code.upper() and normalize_name(p.name) == target
                    and _lang_ok(p, cand) and _variant_ok(p, cand)):
                return [MatchResult(p.id, p.name, "set_and_name", "strong", 0.95, False,
                                    "Same set code, product name, language and variant")]

    results: list[MatchResult] = []
    if cand.name:
        target = normalize_name(cand.name)
        for p in products:
            if not _lang_ok(p, cand):
                continue  # never suggest a different language version
            score = SequenceMatcher(None, target, normalize_name(p.name)).ratio()
            if score >= 0.6:
                results.append(MatchResult(p.id, p.name, "fuzzy_name", "suggestion", round(score, 3), True,
                                           f"Similar name ({round(score * 100)}% alike). Verify before linking."))
        results.sort(key=lambda r: r.score, reverse=True)
    return results[:suggestions]


def set_by_code(db: Session, code: str, language: str) -> PokemonSet | None:
    return db.scalar(select(PokemonSet).where(PokemonSet.code == code, PokemonSet.language == language))
