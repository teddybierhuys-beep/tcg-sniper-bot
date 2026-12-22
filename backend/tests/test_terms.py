"""Nobody uses the app without agreeing to the current terms, and every agreement is on record."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.database.tenancy import scoped
from app.main import app
from app.models import TermsAcceptance
from app.services import terms
from tests.conftest import PASSWORD


@pytest.fixture
def customer(auth_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "signup_enabled", True)
    c = TestClient(app)
    r = c.post("/api/auth/signup", json={"business_name": "Kaarten A", "email": "a@example.com", "password": PASSWORD,
                                         "accept_terms": True, "business_use": True})
    assert r.status_code == 201, r.text
    return c


def _records(db):
    with scoped(db, None):
        db.expire_all()
        return db.query(TermsAcceptance).order_by(TermsAcceptance.id).all()


def test_signup_records_version_and_exact_text(customer, db):
    row, = _records(db)
    assert row.version == terms.TERMS_VERSION and row.text_sha256 == terms.fingerprint()
    assert row.business_use and row.accepted_at
    assert customer.get("/api/auth/status").json()["needs_terms"] is False
    assert customer.get("/api/inventory").status_code == 200


def test_signup_needs_business_use(auth_client, monkeypatch, db):
    monkeypatch.setattr(get_settings(), "signup_enabled", True)
    r = TestClient(app).post("/api/auth/signup", json={
        "business_name": "Hobby", "email": "h@example.com", "password": PASSWORD, "accept_terms": True,
        "business_use": False})
    assert r.status_code == 422 and _records(db) == []


def test_team_member_must_agree_before_using_the_app(customer, db):
    r = customer.post("/api/team/users", json={"username": "helper", "password": PASSWORD})
    helper = TestClient(app)
    helper.post("/api/auth/login", json={"username": "helper", "password": PASSWORD})
    assert helper.get("/api/auth/status").json()["needs_terms"] is True
    for path in ("/api/inventory", "/api/me", "/api/settings", "/api/simple/home"):
        assert helper.get(path).status_code == 428, path
    accept = {"version": terms.TERMS_VERSION, "accept": False}
    assert helper.post("/api/auth/accept-terms", json=accept).status_code == 422
    assert helper.post("/api/auth/accept-terms", json={"version": "old", "accept": True}).status_code == 409
    assert helper.get("/api/inventory").status_code == 428
    accept["accept"] = True
    assert helper.post("/api/auth/accept-terms", json=accept).status_code == 200
    assert helper.post("/api/auth/accept-terms", json=accept).status_code == 200   # twice = still one record
    assert helper.get("/api/inventory").status_code == 200
    assert len(_records(db)) == 2
    # removing the login removes the record with it
    assert customer.delete(f"/api/team/users/{r.json()['id']}").status_code == 204
    assert len(_records(db)) == 1


def test_new_version_asks_everyone_again_but_leaving_stays_possible(customer, monkeypatch, db):
    monkeypatch.setattr(terms, "TERMS_VERSION", "2099-01-01")
    assert customer.get("/api/auth/status").json()["needs_terms"] is True
    assert customer.get("/api/inventory").status_code == 428
    # no agreement needed to look at the subscription, take the data along or leave
    assert customer.get("/api/billing").status_code == 200
    assert "terms_acceptances" in customer.get("/api/account/export").json()["tables"]
    # ... but it is needed to buy a subscription
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    assert customer.post("/api/billing/checkout", json={"plan": "basic"}).status_code == 428
    monkeypatch.setattr(get_settings(), "mollie_api_key", "")
    assert customer.post("/api/auth/accept-terms", json={"version": "2099-01-01", "accept": True}).status_code == 200
    assert customer.get("/api/inventory").status_code == 200
    assert [r.version for r in _records(db)][1] == "2099-01-01"
    assert customer.post("/api/account/delete", json={"confirm_name": "Kaarten A"}).status_code == 200
    assert _records(db) == []


def test_app_owner_is_not_asked_but_their_team_is(auth_client):
    assert auth_client.get("/api/auth/status").json()["needs_terms"] is False
    auth_client.post("/api/team/users", json={"username": "brother", "password": PASSWORD})
    brother = TestClient(app)
    brother.post("/api/auth/login", json={"username": "brother", "password": PASSWORD})
    assert brother.get("/api/inventory").status_code == 428


def test_business_details_are_filled_in(client, monkeypatch):
    draft = client.get("/api/legal/voorwaarden").json()
    assert draft["draft"] and "[KvK-nummer volgt]" in draft["markdown"]
    for key, value in {"legal_name": "Voorbeeld BV", "legal_kvk": "12345678", "legal_address": "Straat 1, Utrecht",
                       "legal_city": "Utrecht", "support_email": "hulp@example.com"}.items():
        monkeypatch.setattr(get_settings(), key, value)
    for name in terms.DOCS:
        doc = client.get(f"/api/legal/{name}").json()
        assert not doc["draft"] and "Voorbeeld BV" in doc["markdown"]
        assert "{{" not in doc["markdown"] and "[" not in doc["markdown"]


def test_admin_sees_who_agreed(auth_client, customer):
    data = auth_client.get("/api/admin/workspaces").json()
    row = next(w for w in data["workspaces"] if w["name"] == "Kaarten A")
    assert row["terms_version"] == data["terms_version"] and row["terms_accepted_at"]
    assert "KvK-nummer" in data["legal_missing"]
