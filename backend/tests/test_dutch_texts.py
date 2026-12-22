"""What the user reads: Dutch money notation, readable form errors, and no example data for customers."""
from app.core.nl import euro, nl
from tests.test_workspaces import owner, signup_on, two_shops  # noqa: F401  (fixtures)


def test_money_and_numbers_in_dutch_notation():
    assert euro(5499) == "€ 54,99" and euro(123456789) == "€ 1.234.567,89"
    assert euro(-250) == "-€ 2,50" and euro(None) == "onbekend"
    assert nl(12.5) == "12,5" and nl(3.0) == "3"


def test_form_errors_name_the_field_in_dutch(auth_client):
    r = auth_client.post("/api/shops", json={"website": "https://x.nl", "country": "NL"})
    assert r.status_code == 422 and r.json()["detail"] == "Naam is nog leeg."
    r = auth_client.post("/api/inventory/lots", json={"product_id": 1, "quantity": 0, "unit_price_cents": -1})
    assert r.json()["detail"] == "Aantal moet minstens 1 zijn. Prijs per stuk mag niet lager zijn dan nul."
    assert auth_client.get("/api/products/abc").json()["detail"] == "Product moet een getal zijn."


def test_form_errors_never_repeat_a_password(client):
    r = client.post("/api/auth/setup", json={"username": "ab", "password": "geheim"})
    assert r.status_code == 422 and "geheim" not in r.text and "Wachtwoord moet minstens" in r.json()["detail"]


def test_customers_do_not_see_example_data(owner, two_shops):  # noqa: F811
    assert owner.post("/api/demo/seed").status_code == 200
    a, _ = two_shops
    for path in ("products", "sets", "shops", "market", "opportunities", "scanner/logs", "releases?include_past=true"):
        assert len(owner.get(f"/api/{path}").json()) > 0, path
        assert a.get(f"/api/{path}").json() == [], path
    assert a.get("/api/scanner/status").json()["shops"] == []
    seen = a.get("/api/overview").json()
    assert seen["demo_data_present"] is False and seen["counts"]["products_total"] == 0
    assert seen["recent_scans"] == [] and seen["charts"]["stock_availability"] == []
