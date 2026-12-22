"""Finding a product by describing it in your own words."""
from datetime import datetime, timezone

import pytest

from app.models import (
    DiscoveredPage, PokemonSet, Product, ProductCategory, ProductIdentifier, ProductWatchlist, Shop, StockSnapshot,
)
from app.services.bootstrap import ensure_builtin_data
from app.services.product_search import search
from tests.test_workspaces import _signup, owner, signup_on  # noqa: F401


@pytest.fixture
def catalogue(db):
    ensure_builtin_data(db)
    cats = {c.name: c.id for c in db.query(ProductCategory)}
    sets = {}
    for code, name, lang, about in [
        ("PRE", "Prismatic Evolutions", "EN", None), ("OBF", "Obsidian Flames", "EN", None),
        ("SSP", "Surging Sparks", "EN", None), ("MEW", "151", "EN", None), ("SV2A", "Pokémon Card 151", "JP", None),
        ("XYZ", "Moonlit Harbour", "EN", "De set met de vuurtoren op de verpakking"),
    ]:
        sets[code] = PokemonSet(name=name, code=code, language=lang, description=about)
        db.add(sets[code])
    db.flush()
    for name, code, cat, lang in [
        ("Prismatic Evolutions Elite Trainer Box", "PRE", "Elite Trainer Box", "EN"),
        ("Prismatic Evolutions Booster Bundle", "PRE", "Booster bundle", "EN"),
        ("Prismatic Evolutions Surprise Box", "PRE", "Special collection", "EN"),
        ("Obsidian Flames Booster Box", "OBF", "Booster box", "EN"),
        ("Obsidian Flames Elite Trainer Box", "OBF", "Elite Trainer Box", "EN"),
        ("Surging Sparks Booster Box", "SSP", "Booster box", "EN"),
        ("Surging Sparks Booster Pack", "SSP", "Booster pack", "EN"),
        ("151 Ultra Premium Collection", "MEW", "Special collection", "EN"),
        ("Pokémon Card 151 Booster Box", "SV2A", "Booster box", "JP"),
        ("Charizard ex Mini Tin", None, "Tin", "EN"),
        ("Pikachu Tin", None, "Tin", "EN"),
        ("Moonlit Harbour Booster Box", "XYZ", "Booster box", "EN"),
    ]:
        db.add(Product(name=name, set_id=sets[code].id if code else None, category_id=cats[cat], language=lang))
    db.commit()
    return db


def names(db, q):
    return [h.item.name for h in search(db, q).products]


@pytest.mark.parametrize("question,first", [
    ("prismatic evolutions etb", "Prismatic Evolutions Elite Trainer Box"),
    ("die doos met 9 pakjes en dobbelstenen van eevee", "Prismatic Evolutions Elite Trainer Box"),
    ("prizmatic evolutoins trianer box", "Prismatic Evolutions Elite Trainer Box"),     # typing mistakes
    ("prismatische evoluties bundel", "Prismatic Evolutions Booster Bundle"),
    ("surprise doos", "Prismatic Evolutions Surprise Box"),
    ("grote doos met 36 pakjes van de vuurdraak", "Obsidian Flames Booster Box"),
    ("box of 36 packs with the fire dragon", "Obsidian Flames Booster Box"),
    ("blikje met karizard", "Charizard ex Mini Tin"),
    ("ik zoek dat blikje met die gele muis", "Pikachu Tin"),
    ("Blechdose Glurak", "Charizard ex Mini Tin"),                                      # German name
    ("los pakje surging sparks", "Surging Sparks Booster Pack"),
    ("japanse 151 display", "Pokémon Card 151 Booster Box"),
    ("151 upc", "151 Ultra Premium Collection"),
    ("obsidianflames boosterbox", "Obsidian Flames Booster Box"),
    ("doos met de vuurtoren", "Moonlit Harbour Booster Box"),                           # the set's description
    ("obsid", None),                                                                    # still typing
])
def test_description_finds_the_product(catalogue, question, first):
    found = names(catalogue, question)
    assert found, question
    assert found[0] == first or first is None and all("Obsidian" in n for n in found)


def test_only_products_that_fit_are_shown(catalogue):
    assert names(catalogue, "surging sparks booster box") == ["Surging Sparks Booster Box"]
    assert set(names(catalogue, "tin")) == {"Charizard ex Mini Tin", "Pikachu Tin"}
    assert set(names(catalogue, "eevee")) == {n for n in names(catalogue, "prismatic evolutions")}


def test_says_what_it_understood_and_what_not(catalogue):
    r = search(catalogue, "groene etb met de vuurdraak")
    assert {"word": "vuurdraak", "found": "Charizard"} in r.understood and r.unknown == ["groene"]
    assert r.products[0].item.name == "Obsidian Flames Elite Trainer Box"
    assert {"word": "vuurdraak", "found": "Charizard (Obsidian Flames)"} in r.products[0].matched


def test_known_set_that_is_not_in_the_catalogue_is_not_guessed(catalogue):
    r = search(catalogue, "destined rivals etb")
    assert r.missing == ["Destined Rivals"] and r.products == []


def test_other_language_is_only_a_maybe(catalogue):
    hits = search(catalogue, "japanse etb obsidian flames").products
    assert hits and hits[0].item.name == "Obsidian Flames Elite Trainer Box" and not hits[0].strong


@pytest.mark.parametrize("question", ["fietsband", "ik zoek een product", "???", "pokemon", "12", "  "])
def test_nothing_found_gives_nothing(catalogue, question):
    assert search(catalogue, question).products == []


def test_ean_and_new_shop_pages(catalogue):
    db = catalogue
    p = db.query(Product).filter_by(name="Pikachu Tin").one()
    db.add(ProductIdentifier(product_id=p.id, kind="gtin", value="00820650853470"))
    shop = Shop(name="Intertoys", website="https://www.intertoys.nl", country="NL")
    db.add(shop)
    db.flush()
    db.add(DiscoveredPage(shop_id=shop.id, url="https://www.intertoys.nl/pokemon-tcg-destined-rivals-elite-trainer-box"))
    db.commit()
    assert names(db, "0820650 853470") == ["Pikachu Tin"]
    r = search(db, "team rocket trainer box")
    assert [page.url.rsplit("/", 1)[1] for page, _ in (h.item for h in r.pages)] == [
        "pokemon-tcg-destined-rivals-elite-trainer-box"] and r.products == []


def test_api(auth_client, catalogue):
    r = auth_client.get("/api/search", params={"q": "blikje met de vuurdraak"})
    assert r.status_code == 200, r.text
    first = r.json()["products"][0]
    assert first["name"] == "Charizard ex Mini Tin" and first["strong"] and first["shops"] == []
    p = catalogue.get(Product, first["id"])
    shop = Shop(name="Winkel", website="https://winkel.example", country="NL")
    catalogue.add(shop)
    catalogue.flush()
    catalogue.add_all([
        ProductWatchlist(product_id=p.id, shop_id=shop.id, product_url="https://winkel.example/tin", is_active=True),
        StockSnapshot(product_id=p.id, shop_id=shop.id, observed_at=datetime.now(timezone.utc), stock_status="in_stock",
                      price_cents=1299, source="manual")])
    catalogue.commit()
    link = auth_client.get("/api/search", params={"q": "blikje met de vuurdraak"}).json()["products"][0]["shops"][0]
    assert (link["shop"], link["status"], link["price_cents"]) == ("Winkel", "in_stock", 1299) and link["seen_at"]
    listed = auth_client.get("/api/products", params={"q": "blikje met de vuurdraak"}).json()
    assert listed[0]["name"] == "Charizard ex Mini Tin"
    assert auth_client.get("/api/search?q=%00%00").status_code == 200
    assert auth_client.get("/api/search?q=a").status_code == 422


def test_needs_login(client):
    assert client.get("/api/search?q=tin").status_code == 401


def test_other_business_does_not_find_my_products(owner, signup_on):  # noqa: F811
    a, b = _signup("Kaarten A", "a@example.com"), _signup("Kaarten B", "b@example.com")
    a.post("/api/products", json={"name": "Geheime Tin", "language": "NL", "notes": "voor de beurs"})
    assert [p["name"] for p in a.get("/api/search?q=blikje voor de beurs").json()["products"]] == ["Geheime Tin"]
    assert b.get("/api/search?q=geheime tin").json()["products"] == []
