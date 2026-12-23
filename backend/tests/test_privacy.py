"""AVG/GDPR: leave the waiting list, correct your data, be really deleted, and nothing kept too long."""
import json
import logging
import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.database.tenancy import scoped
from app.main import app
from app.models import LoginLink, User, WaitlistEntry, Workspace
from app.services import mail, privacy, terms
from tests.conftest import PASSWORD
from tests.test_workspaces import _signup


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(get_settings(), "signup_enabled", True)
    monkeypatch.setattr(limiter, "enabled", False)


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "configured", lambda: True)
    monkeypatch.setattr(mail, "send", lambda to, subject, text, client=None: sent.append((to, text)) or True)
    return sent


def _join(email: str, **kw):
    r = TestClient(app).post("/api/waitlist", json={"email": email, "language": "de", "consent": True, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _emails(db) -> set[str]:
    with scoped(db, None):
        db.expire_all()
        return {e.email for e in db.query(WaitlistEntry)}


def _link(text: str, purpose: str) -> str:
    return re.search(rf"/warteliste#{purpose}=(\S+)", text)[1]


def test_confirm_and_leave_through_the_mail(auth_client, db, outbox):
    me = _join("a@example.com")
    friend = _join("friend@example.com", ref=me["code"])
    to, text = outbox[0]
    assert to == "a@example.com" and "?ref=" not in text          # no promotion before the address is confirmed
    public = TestClient(app)
    confirm, remove = _link(text, "confirm"), _link(text, "remove")
    assert public.post("/api/waitlist/confirm", json={"token": remove}).status_code == 404   # each link has one purpose
    assert public.post("/api/waitlist/confirm", json={"token": me["remove_token"]}).status_code == 404
    assert public.post("/api/waitlist/confirm", json={"token": confirm}).json()["confirmed"] is True
    data = auth_client.get("/api/waitlist/admin").json()
    assert data["confirmed"] == 1 and {e["email"]: e["confirmed"] for e in data["entries"]}["friend@example.com"] is False
    assert public.post("/api/waitlist/leave", json={"token": remove}).status_code == 200
    assert _emails(db) == {"friend@example.com"}                   # the person they brought in stays
    assert public.post("/api/waitlist/leave", json={"token": remove}).status_code == 200    # clicking twice is fine
    assert public.get(f"/api/waitlist/me/{friend['code']}").json()["position"] == 1


@pytest.mark.parametrize("token", ["", "1", "1.", "x.y", "1.é", "²." + "a" * 64, "1." + "0" * 64, "99999999999999999999.a"])
def test_made_up_links_do_nothing(auth_client, db, token):
    _join("a@example.com")
    assert TestClient(app).post("/api/waitlist/confirm", json={"token": token}).status_code == 404
    TestClient(app).post("/api/waitlist/leave", json={"token": token})
    assert _emails(db) == {"a@example.com"}


def test_public_code_cannot_remove_anyone(auth_client, db):
    me = _join("a@example.com")
    TestClient(app).post("/api/waitlist/leave", json={"token": me["code"]})
    assert _emails(db) == {"a@example.com"}


def test_new_leave_link_does_not_reveal_who_is_on_the_list(auth_client, outbox):
    _join("a@example.com")
    outbox.clear()
    ask = lambda email: TestClient(app).post("/api/waitlist/leave-link", json={"email": email}).json()  # noqa: E731
    assert ask("A@example.com") == ask("nobody@example.com")
    assert [to for to, _ in outbox] == ["a@example.com"] and _link(outbox[0][1], "remove")


def test_app_owner_can_remove_an_entry(auth_client, db):
    _join("a@example.com")
    entry_id = auth_client.get("/api/waitlist/admin").json()["entries"][0]["id"]
    assert _signup("Shop", "s@example.com").delete(f"/api/waitlist/admin/{entry_id}").status_code == 403
    assert auth_client.delete(f"/api/waitlist/admin/{entry_id}").status_code == 204
    assert auth_client.delete(f"/api/waitlist/admin/{entry_id}").status_code == 404
    assert _emails(db) == set()


def test_old_waitlist_entries_are_deleted_at_night(auth_client, db):
    from app.services.scheduler import _cleanup_job
    old = _join("old@example.com")
    _join("new@example.com", ref=old["code"])
    with scoped(db, None):
        db.query(WaitlistEntry).filter(WaitlistEntry.email == "old@example.com").update(
            {"consent_at": datetime.now(timezone.utc) - timedelta(days=366)})
        db.commit()
    _cleanup_job()
    assert _emails(db) == {"new@example.com"}


def test_correct_name_and_address(auth_client, db, outbox):
    shop = _signup("Kaarten A", "old@example.com")
    _signup("Kaarten B", "b@example.com")
    outbox.clear()
    TestClient(app).post("/api/auth/forgot", json={"email": "old@example.com"})    # an open link to the old address
    change = {"business_name": "Kaarten Nieuw", "email": "New@example.com", "password": PASSWORD}
    assert shop.put("/api/account", json={**change, "password": "wrong"}).status_code == 400
    assert shop.put("/api/account", json={**change, "email": "B@example.com"}).status_code == 409
    assert shop.put("/api/account", json={**change, "business_name": "  "}).status_code == 422
    r = shop.put("/api/account", json=change)
    assert r.json() == {"business_name": "Kaarten Nieuw", "email": "new@example.com", "username": "new@example.com"}
    assert outbox[-1][0] == "old@example.com" and "gewijzigd" in outbox[-1][1]
    with scoped(db, None):
        assert db.query(LoginLink).count() == 0
        assert db.query(User).filter(User.email == "old@example.com").count() == 0
    login = lambda name: TestClient(app).post("/api/auth/login", json={"username": name, "password": PASSWORD}).status_code  # noqa: E731
    assert login("new@example.com") == 200 and login("old@example.com") == 401


def test_only_the_owner_changes_the_account(auth_client):
    shop = _signup("Kaarten A", "a@example.com")
    shop.post("/api/team/users", json={"username": "helper", "password": PASSWORD})
    helper = TestClient(app)
    helper.post("/api/auth/login", json={"username": "helper", "password": PASSWORD})
    helper.post("/api/auth/accept-terms", json={"version": terms.TERMS_VERSION, "accept": True})
    assert helper.get("/api/account").status_code == 403
    assert helper.put("/api/account", json={"business_name": "Mine", "password": PASSWORD}).status_code == 403


def test_deleting_an_account_also_clears_the_waitlist(auth_client, db):
    me = _join("a@example.com")
    _join("friend@example.com", ref=me["code"])
    shop = _signup("Kaarten A", "a@example.com")
    export = shop.get("/api/account/export").json()
    assert [e["email"] for e in export["tables"]["waitlist_entries"]] == ["a@example.com"]
    assert shop.post("/api/account/delete", json={"confirm_name": "Kaarten A"}).status_code == 200
    assert _emails(db) == {"friend@example.com"}


def test_app_owner_deletes_a_customer(auth_client, db):
    _signup("Kaarten A", "a@example.com")
    other = _signup("Kaarten B", "b@example.com")
    rows = {w["name"]: w["id"] for w in auth_client.get("/api/admin/workspaces").json()["workspaces"]}
    url = f"/api/admin/workspaces/{rows['Kaarten A']}/delete"
    assert other.post(url, json={"confirm_name": "Kaarten A"}).status_code == 403
    assert auth_client.post(url, json={"confirm_name": "Kaarten"}).status_code == 400
    own = auth_client.get("/api/billing").json()["workspace_name"]
    assert auth_client.post("/api/admin/workspaces/1/delete", json={"confirm_name": own}).status_code == 400
    assert auth_client.post(url, json={"confirm_name": "Kaarten A"}).status_code == 200
    with scoped(db, None):
        assert {u.username for u in db.query(User)} == {"trainer", "b@example.com"}
    assert other.get("/api/account").status_code == 200


def test_when_a_stopped_customer_must_be_deleted(monkeypatch):
    now = datetime(2027, 6, 1, tzinfo=timezone.utc)
    ws = Workspace(name="X", plan="trial", trial_ends_at=now - timedelta(days=10))
    assert privacy.delete_after(ws, now) is None                   # billing is off: everyone has access
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    assert privacy.delete_after(ws, now) == now + timedelta(days=355)
    ws.plan, ws.paid_until = "pro", now + timedelta(days=1)
    assert privacy.delete_after(ws, now) is None                   # still paid
    ws.paid_until = now - timedelta(days=5)
    assert privacy.delete_after(ws, now) == now + timedelta(days=360)   # counts from the last paid day


def test_logs_hold_no_addresses(auth_client, caplog, outbox):
    caplog.set_level(logging.INFO)
    shop = _signup("Kaarten A", "secret@example.com")
    _join("waiting@example.com")
    TestClient(app).post("/api/auth/forgot", json={"email": "secret@example.com"})
    token = re.search(r"/welkom#(\S+)", outbox[-1][1])[1]
    TestClient(app).post("/api/auth/link", json={"token": token, "new_password": PASSWORD + "2"})
    shop.post("/api/auth/login", json={"username": "secret@example.com", "password": "wrong-password"})
    assert "one-time link" in caplog.text and "example.com" not in caplog.text


def test_mail_has_a_reply_address(monkeypatch):
    import httpx
    cfg = get_settings()
    for key, value in {"resend_api_key": "re_x", "mail_from": "x@example.com", "support_email": "help@example.com"}.items():
        monkeypatch.setattr(cfg, key, value)
    seen = {}
    client = httpx.Client(transport=httpx.MockTransport(lambda r: seen.update(json.loads(r.content)) or httpx.Response(200)))
    assert mail.send("a@example.com", "s", "t", client)
    assert seen["reply_to"] == "help@example.com"


def test_waitlist_privacy_in_english_and_german(client):
    en, de = (client.get(f"/api/legal/wachtlijst-{lang}").json()["markdown"] for lang in ("en", "de"))
    assert "[company name to follow]" in en and "[Firmenname folgt]" in de
    assert "{{" not in en + de and "volgt]" not in en + de
