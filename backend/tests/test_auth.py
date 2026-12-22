from tests.conftest import PASSWORD


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok", "database": "ok"}


def test_setup_required_on_empty_database(client):
    assert client.get("/api/auth/status").json() == {
        "setup_required": True, "authenticated": False, "username": None, "is_owner": False, "simple_mode": False,
        "workspace_name": None, "is_platform_admin": False, "has_access": True, "signup_enabled": False,
        "two_step_enabled": False, "needs_terms": False, "terms_version": None, "support_email": None}


def test_setup_creates_account_once(client):
    assert client.post("/api/auth/setup", json={"username": "trainer", "password": PASSWORD}).status_code == 201
    status = client.get("/api/auth/status").json()
    assert status["authenticated"] and not status["setup_required"]
    second = client.post("/api/auth/setup", json={"username": "other", "password": PASSWORD})
    assert second.status_code == 409


def test_short_password_rejected(client):
    assert client.post("/api/auth/setup", json={"username": "trainer", "password": "short"}).status_code == 422


def test_protected_routes_require_login(client):
    for path in ("/api/overview", "/api/settings"):
        assert client.get(path).status_code == 401


def test_login_logout_flow(auth_client):
    auth_client.post("/api/auth/logout")
    assert auth_client.get("/api/overview").status_code == 401
    assert auth_client.post("/api/auth/login", json={"username": "trainer", "password": "wrong-password"}).status_code == 401
    assert auth_client.post("/api/auth/login", json={"username": "trainer", "password": PASSWORD}).status_code == 200
    assert auth_client.get("/api/overview").status_code == 200


def test_session_cookie_is_httponly(client):
    r = client.post("/api/auth/setup", json={"username": "trainer", "password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_password_not_stored_in_plain_text(auth_client, db):
    from app.models import User
    user = db.query(User).one()
    assert PASSWORD not in user.password_hash and user.password_hash.startswith("$2")


def test_login_rate_limited(auth_client):
    auth_client.post("/api/auth/logout")
    codes = [auth_client.post("/api/auth/login", json={"username": "trainer", "password": "nope-nope-nope"}).status_code
             for _ in range(7)]
    assert 429 in codes


def test_change_password(auth_client):
    r = auth_client.post("/api/auth/change-password",
                         json={"current_password": PASSWORD, "new_password": "another-long-password"})
    assert r.status_code == 200
    auth_client.post("/api/auth/logout")
    assert auth_client.post("/api/auth/login", json={"username": "trainer", "password": PASSWORD}).status_code == 401
    assert auth_client.post("/api/auth/login",
                            json={"username": "trainer", "password": "another-long-password"}).status_code == 200


def test_contact_address_comes_from_the_settings(client, monkeypatch):
    """The Contact button shows SUPPORT_EMAIL; without it there is no address (and no button)."""
    from app.core.config import get_settings
    client.post("/api/auth/setup", json={"username": "trainer", "password": PASSWORD})
    assert client.get("/api/auth/status").json()["support_email"] is None
    monkeypatch.setattr(get_settings(), "support_email", " hulp@example.com ")
    assert client.get("/api/auth/status").json()["support_email"] == "hulp@example.com"
