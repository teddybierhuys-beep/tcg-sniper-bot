from app.models import PokemonSet, Product, ProductIdentifier
from app.services.matching import MatchCandidate, match_product, normalize_gtin, normalize_name


def test_gtin_checksum():
    assert normalize_gtin("0820650853470") == "00820650853470"   # valid EAN-13
    assert normalize_gtin("0820650853471") is None              # wrong check digit
    assert normalize_gtin("4006381333931") == "04006381333931"
    assert normalize_gtin("96385074") == "00000096385074"       # EAN-8
    assert normalize_gtin("abc") is None and normalize_gtin("123") is None


def test_name_normalisation():
    assert normalize_name("Pokémon TCG: Prismatic Evolutions – Elite Trainer Box") == \
        normalize_name("prismatic evolutions elite trainer box")


def _setup(db):
    s = PokemonSet(name="Demo Set", code="DS1", language="EN")
    db.add(s); db.flush()
    en = Product(name="Demo Set Elite Trainer Box", set_id=s.id, language="EN")
    de = Product(name="Demo Set Elite Trainer Box", set_id=None, language="DE")
    db.add_all([en, de]); db.flush()
    db.add(ProductIdentifier(product_id=en.id, kind="gtin", value=normalize_gtin("0820650853470")))
    db.commit()
    return en, de


def test_gtin_match_is_exact(db):
    en, _ = _setup(db)
    [r] = match_product(db, MatchCandidate(gtin="0820650853470", language="EN"))
    assert r.product_id == en.id and r.confidence == "exact" and not r.needs_review


def test_gtin_match_with_other_language_flagged(db):
    _setup(db)
    [r] = match_product(db, MatchCandidate(gtin="0820650853470", language="DE"))
    assert r.needs_review


def test_set_code_and_name_match(db):
    en, _ = _setup(db)
    [r] = match_product(db, MatchCandidate(set_code="DS1", name="Pokémon Demo Set Elite Trainer Box", language="EN"))
    assert r.product_id == en.id and r.confidence == "strong"


def test_fuzzy_is_only_a_suggestion_and_respects_language(db):
    en, de = _setup(db)
    results = match_product(db, MatchCandidate(name="Demo Set ETB Elite Trainer", language="EN"))
    assert results and all(r.confidence == "suggestion" and r.needs_review for r in results)
    assert de.id not in [r.product_id for r in results]


def test_variant_mismatch_not_strong(db):
    en, _ = _setup(db)
    results = match_product(db, MatchCandidate(set_code="DS1", name="Demo Set Elite Trainer Box", language="EN",
                                               variant="Pokémon Center exclusive"))
    assert all(r.confidence != "strong" for r in results)
