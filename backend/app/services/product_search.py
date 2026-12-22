"""Find products from a description in someone's own words.

"de japanse doos met die vuurdraak" -> Japanese boxes with Charizard, or from a set known for it.

It works without an AI service, in these steps:
  1. Typing mistakes are corrected towards words the catalogue or the word list knows.
  2. Known phrases (search_words.py, Dutch/English/German) become a product type, a card language,
     a set or a Pokémon. Remaining words are looked up in the product, its set and its notes.
  3. Every product gets a score: the share of the description that fits it. The wrong type or
     language lowers it. Only products close to the best score are returned.

The result says how each word was understood, so a person can judge it: this is a suggestion,
never used to decide that two products are the same (see matching.py for that).
"""
import re
import unicodedata
from dataclasses import dataclass, field
from difflib import get_close_matches

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import DiscoveredPage, Product, ProductWatchlist, Shop
from app.services import search_words as words
from app.services.discovery import page_name

MAX_WORDS = 20
MAX_PAGES = 1000           # newest shop pages that are looked through
MIN_SCORE = 0.35
NEAR_BEST = 0.65           # keep results that score at least this share of the best one
STRONG_SCORE = 0.8


def tokenize(raw: str) -> list[str]:
    s = unicodedata.normalize("NFKD", (raw or "").lower().replace("ß", "ss").replace("&", " and "))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\b(\d+)([a-z]{4,})", r"\1 \2", s)   # 36pakjes
    return [t for t in re.findall(r"[a-z0-9]+", s) if t not in ("pokemon", "tcg")]


# ---------- the word list, prepared once ----------
@dataclass(frozen=True)
class Phrase:
    kind: str                       # type | language | set | character
    label: str
    values: tuple[str, ...] = ()    # type keys or language code


def _phrases() -> dict[tuple[str, ...], Phrase]:
    out: dict[tuple[str, ...], Phrase] = {}

    def add(texts, phrase):
        for t in texts:
            out.setdefault(tuple(tokenize(t)), phrase)
    for key, names in words.TYPE_NAMES.items():
        add(names, Phrase("type", words.TYPE_LABELS[key], (key,)))
    for keys, names in words.TYPE_DESCRIPTIONS:
        add(names, Phrase("type", " / ".join(words.TYPE_LABELS[k] for k in keys), keys))
    for code, names in words.LANGUAGES.items():
        add(names, Phrase("language", code, (code,)))
    for name, other in words.SETS.items():
        add([name, *other], Phrase("set", name))
    for name, (other, _sets) in words.CHARACTERS.items():
        add([name, *other], Phrase("character", name))
    return out


PHRASES = _phrases()
LONGEST = max(len(p) for p in PHRASES)
TYPE_NAMES = {tuple(tokenize(n)): key for key, names in words.TYPE_NAMES.items() for n in names}
SAME = {w: group for group in words.SAME_WORDS for w in group}
KNOWN_WORDS = {w for p in PHRASES for w in p} | set(SAME) | words.IGNORE


# ---------- what is searched ----------
@dataclass
class Doc:
    item: object                                  # Product, or (DiscoveredPage, shop name)
    tokens: dict[str, float]                      # word -> how much a hit on it counts
    types: set[str]
    language: str | None
    codes: list[str] = field(default_factory=list)


def _types_in(tokens: list[str]) -> set[str]:
    found, i = set(), 0
    while i < len(tokens):
        for n in range(min(LONGEST, len(tokens) - i), 0, -1):
            if key := TYPE_NAMES.get(tuple(tokens[i:i + n])):
                found.add(key)
                i += n - 1
                break
        i += 1
    return found


def _doc(item, name: str, language: str | None = None, extra: list[tuple[str | None, float]] = (),
         category: str | None = None, codes: list[str] = ()) -> Doc:
    tokens: dict[str, float] = {}
    for text, weight in [(name, 1.0), *extra]:
        found = tokenize(text or "")
        for t in found:
            tokens[t] = max(weight, tokens.get(t, 0))
        if weight > 0.8:
            for a, b in zip(found, found[1:]):         # so "paldeafates" finds "Paldea Fates"
                tokens.setdefault(a + b, weight)
    types = _types_in(tokenize(name))
    if key := words.CATEGORY_TYPES.get((category or "").lower()):
        types.add(key)
    return Doc(item, tokens, types, language, [c.lower() for c in codes])


def _product_docs(db: Session) -> list[Doc]:
    products = db.scalars(select(Product).options(selectinload(Product.set), selectinload(Product.category),
                                                  selectinload(Product.identifiers))
                          .order_by(Product.priority, Product.name)).all()
    return [_doc(p, p.name, p.language.upper(), [
        (p.set.name if p.set else None, 0.95), (p.set.code if p.set else None, 0.95), (p.variant, 0.95),
        (p.category.name if p.category else None, 0.9), (p.set.description if p.set else None, 0.7), (p.notes, 0.7),
    ], p.category.name if p.category else None, [i.value for i in p.identifiers]) for p in products]


def _page_docs(db: Session) -> list[Doc]:
    """Product pages seen at shops that this business does not follow yet."""
    followed = set(db.scalars(select(ProductWatchlist.product_url).where(ProductWatchlist.product_url.is_not(None))))
    rows = db.execute(select(DiscoveredPage, Shop.name).join(Shop, Shop.id == DiscoveredPage.shop_id)
                      .order_by(DiscoveredPage.first_seen_at.desc()).limit(MAX_PAGES)).all()
    return [_doc((page, shop), page_name(page.url)) for page, shop in rows if page.url not in followed]


# ---------- understanding the description ----------
@dataclass
class Term:
    said: str                                              # the person's own words
    label: str                                             # how it was understood
    kind: str                                              # type | language | set | character | word
    options: list[tuple[tuple[str, ...], float, str]] = field(default_factory=list)   # words to find, value, label
    values: tuple[str, ...] = ()
    weight: float = 1.0

    @property
    def names_it(self) -> bool:
        return self.kind in ("set", "character")


def _correct(token: str, catalogue: set[str]) -> str:
    """The closest known word for a typing mistake, otherwise the word itself."""
    if token in catalogue or token in KNOWN_WORDS or len(token) < 4 or token.isdigit():
        return token
    if any(w.startswith(token) for w in catalogue):
        return token   # still typing, or a short form
    cutoff = 0.77 if len(token) >= 8 else 0.8 if len(token) >= 6 else 0.85
    # Sorted, so the same question always gives the same answer
    close = get_close_matches(token, sorted(w for w in catalogue | KNOWN_WORDS if len(w) >= 4), n=1, cutoff=cutoff)
    return close[0] if close else token


def _term(phrase: Phrase, said: str) -> Term:
    if phrase.kind == "set":
        return Term(said, phrase.label, "set", [(tuple(tokenize(phrase.label)), 1.0, phrase.label)])
    if phrase.kind == "character":
        options = [(tuple(tokenize(phrase.label)), 1.0, phrase.label)]
        options += [(tuple(tokenize(s)), 0.75, f"{phrase.label} ({s})") for s in words.CHARACTERS[phrase.label][1]]
        return Term(said, phrase.label, "character", options)
    return Term(said, phrase.label, phrase.kind, values=phrase.values, weight=0.8 if phrase.kind == "type" else 0.6)


def _one_type(terms: list[Term]) -> list[Term]:
    """'doos met 36 pakjes' names the type twice: keep one type, the most precise reading."""
    types = sorted((t for t in terms if t.kind == "type"), key=lambda t: len(t.values))
    if len(types) < 2:
        return terms
    values = types[0].values
    for t in types[1:]:
        values = tuple(v for v in values if v in t.values) or values
    said = " + ".join(t.said for t in terms if t.kind == "type")
    label = " / ".join(words.TYPE_LABELS[v] for v in values)
    return [t for t in terms if t.kind != "type"] + [Term(said, label, "type", values=values, weight=0.8)]


def understand(query: str, catalogue: set[str]) -> list[Term]:
    said = tokenize(query)[:MAX_WORDS]
    tokens = [_correct(t, catalogue) for t in said]
    terms: list[Term] = []
    i = 0
    while i < len(tokens):
        for n in range(min(LONGEST, len(tokens) - i), 0, -1):
            if phrase := PHRASES.get(tuple(tokens[i:i + n])):
                terms.append(_term(phrase, " ".join(said[i:i + n])))
                i += n
                break
        else:
            t = tokens[i]
            if t not in words.IGNORE and (t in catalogue or not t.isdigit()):
                terms.append(Term(said[i], t, "word", [((w,), 1.0, w) for w in (t, *SAME.get(t, ())) if w]))
            i += 1
    return _one_type(terms)


# ---------- scoring ----------
def _hit(term: Term, doc: Doc) -> tuple[float, str]:
    """How well this part of the description fits (0-1), and through which word."""
    if term.kind == "type":
        found = [v for v in term.values if v in doc.types]
        return (1.0, words.TYPE_LABELS[found[0]]) if found else (0.0, "")
    if term.kind == "language":
        return (1.0, term.label) if doc.language in term.values else (0.0, "")
    best = (0.0, "")
    for option, value, label in term.options:
        if all(w in doc.tokens for w in option):
            best = max(best, (value * min(doc.tokens[w] for w in option), label), key=lambda b: b[0])
    if best[0] == 0 and term.kind == "word" and len(term.label) >= 3:
        for w, weight in doc.tokens.items():   # the start of a word, while someone is typing
            if w.startswith(term.label):
                best = max(best, (0.85 * weight, w), key=lambda b: b[0])
    return best


@dataclass
class Hit:
    item: object
    score: float
    matched: list[dict]   # [{"word": "vuurdraak", "found": "Charizard"}]

    @property
    def strong(self) -> bool:
        return self.score >= STRONG_SCORE


@dataclass
class SearchResult:
    products: list[Hit] = field(default_factory=list)
    pages: list[Hit] = field(default_factory=list)
    understood: list[dict] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)       # words that fit nothing
    missing: list[str] = field(default_factory=list)       # sets/Pokémon we know, but that nothing is linked to


def _score(doc: Doc, terms: list[Term]) -> Hit:
    total = sum(t.weight for t in terms)
    got, matched, factor = 0.0, [], 1.0
    for t in terms:
        value, label = _hit(t, doc)
        got += value * t.weight
        if value:
            matched.append({"word": t.said, "found": label})
        elif t.kind == "type" and doc.types:
            factor *= 0.6
        elif t.kind == "language" and doc.language:
            factor *= 0.6
    naming = [t for t in terms if t.names_it]
    if naming and not any(_hit(t, doc)[0] for t in naming):
        factor *= 0.5
    return Hit(doc.item, round(got / total * factor, 3) if total else 0.0, matched)


def _best(hits: list[Hit], best: float) -> list[Hit]:
    keep = [h for h in hits if h.score >= max(MIN_SCORE, NEAR_BEST * best)]
    return sorted(keep, key=lambda h: -h.score)   # equal scores stay in priority order


def search(db: Session, query: str, include_pages: bool = True) -> SearchResult:
    products = _product_docs(db)
    pages = _page_docs(db) if include_pages else []
    code = re.sub(r"[\s-]", "", query).lower()
    if len(code) >= 6 and any(c.isdigit() for c in code):
        by_code = [Hit(d.item, 1.0, [{"word": query.strip(), "found": "EAN / code"}])
                   for d in products if any(code in c for c in d.codes)]
        if by_code:
            return SearchResult(products=by_code)

    docs = products + pages
    terms = understand(query, {w for d in docs for w in d.tokens})
    result = SearchResult(understood=[{"word": t.said, "found": t.label} for t in terms if t.kind != "word"])
    for t in terms:
        if t.kind in ("type", "language") or any(_hit(t, d)[0] for d in docs):
            continue
        if t.names_it:
            result.missing.append(t.label)
        else:
            result.unknown.append(t.said)
            t.weight = 0.35   # "groene doos": a detail we can't check should not hide the rest
    if not terms or len(result.unknown) == len(terms):
        return result
    product_hits = [_score(d, terms) for d in products]
    page_hits = [_score(d, terms) for d in pages]
    best = max((h.score for h in product_hits + page_hits), default=0.0)
    result.products = _best(product_hits, best)
    result.pages = _best(page_hits, best)
    return result
