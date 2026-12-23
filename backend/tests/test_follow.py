"""Adding a product by pasting a link: what the app fills in by itself."""
import pytest

from app.models import ConnectionStatus, Shop
from app.services.discovery import page_name
from app.services.following import card_language, clean_link, find_links, product_name
from tests.test_workspaces import owner, signup_on, two_shops  # noqa: F401  (fixtures)

LINK = "https://www.intertoys.nl/pokemon-tcg-mega-evolution-elite-trainer-box"


def preview(client, text):
    r = client.post("/api/follow/preview", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()["items"]


@pytest.mark.parametrize("raw, clean", [
    (LINK + "?utm_source=x&gclid=1#foto", LINK),
    ("http://www.Intertoys.nl/abc", "https://www.intertoys.nl/abc"),
    ("https://a.nl/p?variant=12&utm_medium=app", "https://a.nl/p?variant=12"),
    ("https://a.nl/p?a=x%20y&b", "https://a.nl/p?a=x%20y&b"),
    ("ftp://a.nl/x", None), ("https://localhost/x", None), ("https://10.0.0.1/x", None),
    ("https://user:pw@a.nl/x", None), ("https://a.nl:8080/x", None), ("https://[bad/x", None),
])
def test_clean_link(raw, clean):
    assert clean_link(raw) == clean


def test_links_are_found_between_other_words():
    text = f"Kijk! Pokémon ETB {LINK}?utm_source=share.\nwww.dreamland.be/etb-1 en nog eens {LINK} mail@shop.nl/x 54.99/stuk"
    assert find_links(text) == [LINK, "https://www.dreamland.be/etb-1"]


def test_name_and_language_come_from_the_link():
    assert page_name("https://www.bol.com/nl/nl/p/pokemon-booster-box/9300000123456/") == "Pokémon Booster Box"
    assert page_name("https://x.nl/pokemon-etb-151") == "Pokémon ETB 151"
    assert page_name("https://x.nl/products/pokemon-tin-2204567.html") == "Pokémon Tin"
    assert product_name("https://x.nl/p/123456") is None and product_name("https://x.nl/") is None
    assert card_language("Pokémon Japanese Booster Box") == "JP" and card_language("Pokémon ETB") == "EN"


def test_preview_then_follow(auth_client):
    auth_client.post("/api/simple/intertoys/setup", json={"terms_checked": True})
    auth_client.post("/api/shops/known")
    auto, manual, refused, unknown = preview(auth_client, "\n".join([
        LINK, "https://www.dreamland.be/pokemon-tin", "https://www.pokemoncenter.com/pokemon-etb", "https://nieuw.nl/pokemon-tin"]))
    assert (auto["state"], auto["shop"], auto["name"]) == ("automatic", "Intertoys", "Pokémon TCG Mega Evolution Elite Trainer Box")
    assert manual["state"] == "manual" and manual["can_enable"]
    assert refused["state"] == "refused" and not refused["can_enable"]
    assert unknown["state"] == "unknown" and unknown["shop"] is None and unknown["can_enable"]
    assert auto["followed_as"] is None
    r = auth_client.post("/api/simple/watch", json={"url": LINK + "?utm_source=x", "name": "Mijn ETB"}).json()
    assert r["state"] == "automatic" and not r["already"]
    assert preview(auth_client, LINK)[0]["followed_as"] == "Mijn ETB"
    assert auth_client.post("/api/simple/watch", json={"url": LINK}).json()["already"]


def test_follow_for_a_product_that_exists_and_replaced_link(auth_client):
    auth_client.post("/api/simple/intertoys/setup", json={"terms_checked": True})
    pid = auth_client.post("/api/products", json={"name": "Doos", "language": "NL"}).json()["id"]
    first = auth_client.post("/api/simple/watch", json={"url": LINK, "product_id": pid}).json()
    assert first["product_id"] == pid and not first["replaced"]
    assert auth_client.post("/api/simple/watch", json={"url": LINK + "-2", "product_id": pid}).json()["replaced"]


def test_link_without_a_name_asks_for_it(auth_client):
    auth_client.post("/api/simple/intertoys/setup", json={"terms_checked": True})
    r = auth_client.post("/api/simple/watch", json={"url": "https://www.intertoys.nl/123456"})
    assert r.status_code == 422 and "Typ de naam" in r.json()["detail"]


def test_owner_adds_a_new_shop_from_a_link(auth_client, db):
    url = "https://www.kaarten-winkel.nl/pokemon-tin"
    r = auth_client.post("/api/follow/shop", json={"url": url}).json()
    assert r["shop"] == "Kaarten Winkel" and r["state"] == "manual"   # nothing is read before the terms are confirmed
    r = auth_client.post("/api/follow/shop", json={"url": url, "terms_checked": True}).json()
    assert r["state"] == "automatic"
    shop = db.query(Shop).one()
    assert shop.website == "https://www.kaarten-winkel.nl" and shop.automation_permitted and shop.terms_checked_at
    assert auth_client.post("/api/follow/shop", json={"url": "https://winkel.co.uk/x"}).json()["shop"] == "Winkel"


def test_a_shop_that_refuses_stays_off(auth_client, db):
    auth_client.post("/api/shops/known")
    r = auth_client.post("/api/follow/shop", json={"url": "https://www.pokemoncenter.com/x", "terms_checked": True})
    assert r.status_code == 409
    assert db.query(Shop).filter_by(name="Pokémon Center").one().connection_status == ConnectionStatus.unsupported


def test_customers_cannot_add_shops_and_do_not_see_each_other(owner, two_shops):  # noqa: F811
    a, b = two_shops
    assert a.post("/api/follow/shop", json={"url": LINK, "terms_checked": True}).status_code == 403
    owner.post("/api/follow/shop", json={"url": LINK, "terms_checked": True})
    assert not preview(a, "https://nieuw.nl/x-y")[0]["can_enable"]
    assert a.post("/api/simple/watch", json={"url": LINK}).status_code == 201
    assert preview(a, LINK)[0]["followed_as"] and preview(b, LINK)[0]["followed_as"] is None


def test_search_offers_pages_the_app_already_checks(owner, two_shops):  # noqa: F811
    a, _ = two_shops
    owner.post("/api/follow/shop", json={"url": LINK, "terms_checked": True})
    pid = owner.post("/api/simple/watch", json={"url": LINK}).json()["product_id"]
    watch = owner.get(f"/api/products/{pid}").json()["watchlists"][0]["id"]
    owner.post(f"/api/watchlists/{watch}/manual-check", json={"stock_status": "out_of_stock"})
    hit = a.get("/api/search", params={"q": "mega evolution trainer box"}).json()["products"][0]
    assert hit["available"] == [{"shop": "Intertoys", "url": LINK}]
    a.post("/api/simple/watch", json={"url": LINK, "product_id": pid})
    hit = a.get("/api/search", params={"q": "mega evolution trainer box"}).json()["products"][0]
    assert hit["available"] == [] and hit["shops"][0]["shop"] == "Intertoys"
