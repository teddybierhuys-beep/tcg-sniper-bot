import pytest

from app.core.config import Settings, production_problems
from app.main import app, create_app

PUBLIC = {"/api/health", "/api/auth/setup", "/api/auth/login", "/api/auth/login/two-step", "/api/auth/status", "/api/auth/logout",
          # One-time password links and owner recovery: protected by a secret code instead of a login.
          "/api/auth/link", "/api/auth/link/{token}", "/api/auth/owner-reset",
          # Sign-up and "forgot password" (rate limited; sign-up is off unless SIGNUP_ENABLED is set),
          # and Mollie's webhook (which only triggers a lookup at Mollie).
          "/api/auth/signup", "/api/auth/forgot", "/api/billing/webhook",
          "/api/legal/{name}", "/api/auth/offer",   # terms and privacy statement: public texts
          # The public waiting list (rate limited; a personal code only shows that person's place in line).
          "/api/waitlist", "/api/waitlist/stats", "/api/waitlist/me/{code}",
          # Confirm or leave: protected by a signed link that only goes to the address itself.
          "/api/waitlist/confirm", "/api/waitlist/leave", "/api/waitlist/leave-link"}


def test_every_api_route_requires_login(client):
    checked = 0
    for route_path, methods in app.openapi()["paths"].items():
        if not route_path.startswith("/api/") or route_path in PUBLIC:
            continue
        path = route_path
        for part in [p for p in path.split("/") if p.startswith("{")]:
            path = path.replace(part, "1")
        for method in methods:
            m = method.upper()
            r = client.request(m, path, json={} if m != "GET" else None)
            assert r.status_code == 401, f"{m} {route_path} answered {r.status_code} without login"
            checked += 1
    assert checked > 80


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_cross_site_and_form_posts_blocked(auth_client):
    r = auth_client.post("/api/sets", json={"name": "X", "code": "X1", "language": "EN"},
                         headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = auth_client.post("/api/sets", content="name=X", headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 415
    r = auth_client.post("/api/sets", json={"name": "X", "code": "X1", "language": "EN"},
                         headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 201


def test_production_refuses_unsafe_settings():
    bad = Settings(environment="production", cookie_secure=False, secret_key="change-me",
                   frontend_origin="http://x", database_url="sqlite:///x.db")
    assert len(production_problems(bad)) == 4
    good = Settings(environment="production", cookie_secure=True, secret_key="x" * 40,
                    frontend_origin="https://sniper.example", database_url="postgresql+psycopg://u:p@h/db")
    assert production_problems(good) == []


def test_production_app_refuses_to_start(monkeypatch):
    from app.core import config
    monkeypatch.setattr(config, "get_settings", lambda: Settings(environment="production", cookie_secure=False))
    import app.main as main
    monkeypatch.setattr(main, "get_settings", config.get_settings)
    with pytest.raises(RuntimeError, match="Refusing to start"):
        create_app()


def test_no_secrets_in_responses(auth_client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "telegram_bot_token", "999:TOPSECRET")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sk-ant-TOPSECRET")
    for path in ("/api/settings", "/api/telegram", "/api/analyst", "/api/market/sources", "/api/overview", "/api/health"):
        assert "TOPSECRET" not in auth_client.get(path).text


def test_password_hash_never_returned(auth_client):
    for path in ("/api/auth/status", "/api/settings"):
        body = auth_client.get(path).text
        assert "$2b$" not in body and "password_hash" not in body


def test_database_url_is_normalised_for_psycopg():
    from app.core.config import Settings

    assert Settings(database_url="postgres://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"
    assert Settings(database_url="postgresql://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"
    assert Settings(database_url="sqlite:///x.db").database_url == "sqlite:///x.db"


def test_frontend_origin_defaults_to_render_address_only_when_unset():
    from app.core.config import Settings

    assert Settings(_env_file=None, render_external_url="https://x.onrender.com/").frontend_origin == "https://x.onrender.com"
    explicit = Settings(_env_file=None, render_external_url="https://x.onrender.com", frontend_origin="https://mine.example")
    assert explicit.frontend_origin == "https://mine.example"


def test_allowed_origins_include_render_address_and_own_domain():
    from app.core.config import Settings

    cfg = Settings(render_external_url="https://x.onrender.com/", frontend_origin="https://loottracker.nl",
                   extra_origins=" https://loottracker.nl, https://www.loottracker.nl/ ,")
    assert cfg.allowed_origins == ["https://loottracker.nl", "https://x.onrender.com", "https://www.loottracker.nl"]


def test_post_from_own_domain_is_allowed_and_other_site_blocked():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.middleware import SecurityMiddleware

    app = FastAPI()

    @app.post("/api/ping")
    def ping():
        return {"ok": True}

    app.add_middleware(SecurityMiddleware, allowed_origins=["https://x.onrender.com", "https://loottracker.nl"])
    client = TestClient(app)
    assert client.post("/api/ping", json={}, headers={"Origin": "https://loottracker.nl"}).status_code == 200
    assert client.post("/api/ping", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
