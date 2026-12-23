from datetime import date, timedelta


def _set(c, **kw):
    body = {"name": "Test Set", "code": "ts1", "language": "en", "release_date": str(date.today() + timedelta(days=30))}
    body.update(kw)
    return c.post("/api/sets", json=body)


def _cat(c, name="Elite Trainer Box"):
    return next(x["id"] for x in c.get("/api/categories").json() if x["name"] == name)


def test_set_crud_and_uniqueness(auth_client):
    r = _set(auth_client)
    assert r.status_code == 201
    s = r.json()
    assert s["code"] == "TS1" and s["language"] == "EN"
    assert s["schedule"]["status"] == "planned" and s["schedule"]["monitoring_start_at"]
    assert _set(auth_client).status_code == 409
    assert _set(auth_client, language="NL").status_code == 201
    r = auth_client.put(f"/api/sets/{s['id']}", json={"name": "Renamed", "code": "TS1", "language": "EN"})
    assert r.json()["name"] == "Renamed"
    assert auth_client.delete(f"/api/sets/{s['id']}").status_code == 204


def test_product_with_ean_and_duplicates(auth_client):
    sid = _set(auth_client).json()["id"]
    body = {"name": "Test ETB", "set_id": sid, "language": "EN", "category_id": _cat(auth_client),
            "ean": "0820650853470", "product_code": "abc-123", "target_price_cents": 4999, "max_price_cents": 5499}
    r = auth_client.post("/api/products", json=body)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["ean"] == "00820650853470" and p["product_code"] == "ABC123" and p["set_code"] == "TS1"
    # same EAN on another product -> refused
    r2 = auth_client.post("/api/products", json={**body, "name": "Other", "product_code": None})
    assert r2.status_code == 409 and "hoort al bij" in r2.json()["detail"]
    # same name/language/set -> refused
    assert auth_client.post("/api/products", json={**body, "ean": None, "product_code": None}).status_code == 409
    # different language is a different product
    assert auth_client.post("/api/products", json={**body, "language": "DE", "ean": None, "product_code": None}).status_code == 201
    # set with products cannot be deleted
    assert auth_client.delete(f"/api/sets/{sid}").status_code == 409


def test_product_validation(auth_client):
    bad_ean = auth_client.post("/api/products", json={"name": "X", "language": "EN", "ean": "1234567890123"})
    assert bad_ean.status_code == 422
    bad_price = auth_client.post("/api/products", json={"name": "X", "language": "EN",
                                                        "target_price_cents": 5000, "max_price_cents": 4000})
    assert bad_price.status_code == 422


def test_product_search_and_filters(auth_client):
    auth_client.post("/api/products", json={"name": "Alpha Booster Box", "language": "EN", "is_monitored": True})
    auth_client.post("/api/products", json={"name": "Beta Tin", "language": "NL"})
    assert [p["name"] for p in auth_client.get("/api/products?q=booster").json()] == ["Alpha Booster Box"]
    assert len(auth_client.get("/api/products?language=nl").json()) == 1
    assert len(auth_client.get("/api/products?monitored=true").json()) == 1


def test_custom_category(auth_client):
    r = auth_client.post("/api/categories", json={"name": "Premium figure collection"})
    assert r.status_code == 201
    assert auth_client.post("/api/categories", json={"name": "premium FIGURE collection"}).status_code == 409
    builtin = _cat(auth_client)
    assert auth_client.delete(f"/api/categories/{builtin}").status_code == 409
    assert auth_client.delete(f"/api/categories/{r.json()['id']}").status_code == 204


def test_shops_known_and_restrictions(auth_client):
    added = auth_client.post("/api/shops/known").json()["added"]
    assert "Intertoys" in added and "Pokémon Center" in added
    assert auth_client.post("/api/shops/known").json()["added"] == []  # idempotent
    shops = {s["name"]: s for s in auth_client.get("/api/shops").json()}
    assert shops["Pokémon Center"]["connection_status"] == "unsupported"
    assert all(s["connection_status"] != "active" for s in shops.values())  # nothing claims to be live
    sid = shops["Intertoys"]["id"]
    r = auth_client.post(f"/api/shops/{sid}/restrictions", json={"kind": "max_per_order", "max_quantity": 2})
    assert r.status_code == 201
    assert auth_client.get("/api/shops").json()[[s["name"] for s in auth_client.get("/api/shops").json()].index("Intertoys")]["restrictions"][0]["max_quantity"] == 2
    assert auth_client.post("/api/shops", json={"name": "intertoys", "website": "https://x.nl", "country": "nl"}).status_code == 409


def test_watchlist_and_manual_check_feed_overview(auth_client):
    shop = auth_client.post("/api/shops", json={"name": "Shop", "website": "https://shop.example", "country": "NL"}).json()
    p = auth_client.post("/api/products", json={"name": "ETB", "language": "EN", "is_monitored": True}).json()
    w = auth_client.post(f"/api/products/{p['id']}/watchlists",
                         json={"shop_id": shop["id"], "product_url": "https://shop.example/etb"})
    assert w.status_code == 201
    wid = w.json()["id"]
    assert auth_client.post(f"/api/products/{p['id']}/watchlists", json={"shop_id": shop["id"]}).status_code == 409
    r = auth_client.post(f"/api/watchlists/{wid}/manual-check", json={"stock_status": "in_stock", "price_cents": 5499})
    assert r.json()["last_check"]["stock_status"] == "in_stock"
    ov = auth_client.get("/api/overview").json()
    assert ov["counts"]["products_in_stock"] == 1
    assert ov["recent_scans"][0]["message"] == "Zelf gecontroleerd"
    # history now protects product and shop from deletion
    assert auth_client.delete(f"/api/products/{p['id']}").status_code == 409
    assert auth_client.delete(f"/api/shops/{shop['id']}").status_code == 409


def test_bad_url_rejected(auth_client):
    shop = auth_client.post("/api/shops", json={"name": "Shop", "website": "https://shop.example", "country": "NL"}).json()
    p = auth_client.post("/api/products", json={"name": "ETB", "language": "EN"}).json()
    r = auth_client.post(f"/api/products/{p['id']}/watchlists", json={"shop_id": shop["id"], "product_url": "javascript:alert(1)"})
    assert r.status_code == 422


def test_match_endpoint(auth_client):
    auth_client.post("/api/products", json={"name": "ETB", "language": "EN", "ean": "0820650853470"})
    r = auth_client.post("/api/products/match", json={"gtin": "820650853470"})  # UPC-12 form of the same code
    assert r.json()[0]["method"] == "gtin"


def test_shop_cannot_be_marked_active_by_hand(auth_client):
    r = auth_client.post("/api/shops", json={"name": "S", "website": "https://s.example", "country": "NL",
                                             "connection_status": "active"})
    assert r.status_code == 422
