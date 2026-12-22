"""Account lock, per-visitor rate limits and two-step verification."""
from app.core import totp
from app.core.config import get_settings
from tests.conftest import PASSWORD


def _login(c, password=PASSWORD, ip=None):
    headers = {"True-Client-IP": ip} if ip else {}
    return c.post("/api/auth/login", json={"username": "trainer", "password": password}, headers=headers)


def _enable(c) -> tuple[str, list[str]]:
    secret = c.post("/api/auth/two-step/setup", json={"password": PASSWORD}).json()["secret"]
    r = c.post("/api/auth/two-step/enable", json={"code": totp.code_at(secret)})
    assert r.status_code == 200, r.text
    return secret, r.json()["recovery_codes"]


def _next_code(secret):
    # A code works only once, so tests use the next 30-second window's code (one step of clock
    # difference is accepted).
    import time
    return totp.code_at(secret, time.time() + 30)


def test_rate_limit_counts_each_visitor_separately(auth_client):
    auth_client.post("/api/auth/logout")
    # Behind Render every request arrives from Render's proxy; the visitor is in True-Client-IP.
    for _ in range(5):
        assert _login(auth_client, "wrong-password-x", ip="203.0.113.7").status_code == 401
    assert _login(auth_client, "wrong-password-x", ip="203.0.113.7").status_code == 429
    # Someone else (another address) can still log in.
    assert _login(auth_client, ip="198.51.100.20").status_code == 200


def test_garbage_ip_header_falls_back_to_connection(auth_client):
    auth_client.post("/api/auth/logout")
    assert _login(auth_client, ip="not-an-ip").status_code == 200


def test_account_locks_after_many_wrong_passwords_from_many_addresses(auth_client):
    auth_client.post("/api/auth/logout")
    for i in range(get_settings().login_max_failures):
        assert _login(auth_client, "wrong-password-x", ip=f"203.0.113.{i + 1}").status_code == 401
    r = _login(auth_client, ip="198.51.100.20")   # even the right password waits
    assert r.status_code == 429 and "op slot" in r.json()["detail"]


def test_success_resets_failure_count(auth_client):
    auth_client.post("/api/auth/logout")
    for i in range(get_settings().login_max_failures - 1):
        _login(auth_client, "wrong-password-x", ip=f"203.0.113.{i + 1}")
    assert _login(auth_client, ip="198.51.100.20").status_code == 200
    auth_client.post("/api/auth/logout")
    assert _login(auth_client, "wrong-password-x", ip="198.51.100.21").status_code == 401
    assert _login(auth_client, ip="198.51.100.22").status_code == 200


def test_two_step_login_flow(auth_client):
    secret, codes = _enable(auth_client)
    assert len(codes) == 10
    assert auth_client.get("/api/auth/status").json()["two_step_enabled"] is True
    auth_client.post("/api/auth/logout")

    r = _login(auth_client)
    assert r.status_code == 200 and r.json()["two_step_required"] is True
    assert auth_client.get("/api/overview").status_code == 401    # password alone is not enough
    ticket = r.json()["ticket"]
    assert auth_client.post("/api/auth/login/two-step", json={"ticket": ticket, "code": "000000"}).status_code == 401
    r = auth_client.post("/api/auth/login/two-step", json={"ticket": ticket, "code": _next_code(secret)})
    assert r.status_code == 200
    assert auth_client.get("/api/overview").status_code == 200


def test_code_works_only_once(auth_client):
    secret, _ = _enable(auth_client)
    auth_client.post("/api/auth/logout")
    code = _next_code(secret)
    t = _login(auth_client).json()["ticket"]
    assert auth_client.post("/api/auth/login/two-step", json={"ticket": t, "code": code}).status_code == 200
    auth_client.post("/api/auth/logout")
    t = _login(auth_client).json()["ticket"]
    assert auth_client.post("/api/auth/login/two-step", json={"ticket": t, "code": code}).status_code == 401


def test_recovery_code_works_once(auth_client):
    _, codes = _enable(auth_client)
    auth_client.post("/api/auth/logout")
    t = _login(auth_client).json()["ticket"]
    r = auth_client.post("/api/auth/login/two-step", json={"ticket": t, "code": codes[0].lower().replace("-", " ")})
    assert r.status_code == 200 and r.json()["recovery_codes_left"] == 9
    auth_client.post("/api/auth/logout")
    t = _login(auth_client).json()["ticket"]
    assert auth_client.post("/api/auth/login/two-step", json={"ticket": t, "code": codes[0]}).status_code == 401


def test_forged_ticket_rejected(auth_client):
    _enable(auth_client)
    auth_client.post("/api/auth/logout")
    r = auth_client.post("/api/auth/login/two-step", json={"ticket": "nonsense", "code": "123456"})
    assert r.status_code == 401


def test_secret_stored_encrypted(auth_client, db):
    from app.models import User
    secret, codes = _enable(auth_client)
    user = db.query(User).one()
    assert secret not in user.totp_secret
    assert not any(c in (user.recovery_codes or "") for c in codes)


def test_enable_needs_password_and_valid_code(auth_client):
    assert auth_client.post("/api/auth/two-step/setup", json={"password": "wrong"}).status_code == 400
    auth_client.post("/api/auth/two-step/setup", json={"password": PASSWORD})
    assert auth_client.post("/api/auth/two-step/enable", json={"code": "000000"}).status_code == 400
    assert auth_client.get("/api/auth/two-step").json()["enabled"] is False


def test_disable_needs_password_and_code(auth_client):
    secret, _ = _enable(auth_client)
    assert auth_client.post("/api/auth/two-step/disable",
                            json={"password": PASSWORD, "code": "000000"}).status_code == 400
    r = auth_client.post("/api/auth/two-step/disable", json={"password": PASSWORD, "code": _next_code(secret)})
    assert r.status_code == 200
    auth_client.post("/api/auth/logout")
    assert "two_step_required" not in _login(auth_client).json()


def test_new_recovery_codes_replace_old_ones(auth_client):
    secret, old = _enable(auth_client)
    r = auth_client.post("/api/auth/two-step/recovery-codes", json={"password": PASSWORD, "code": _next_code(secret)})
    new = r.json()["recovery_codes"]
    auth_client.post("/api/auth/logout")
    t = _login(auth_client).json()["ticket"]
    assert auth_client.post("/api/auth/login/two-step", json={"ticket": t, "code": old[0]}).status_code == 401
    assert auth_client.post("/api/auth/login/two-step", json={"ticket": t, "code": new[0]}).status_code == 200


def test_owner_reset_code_switches_two_step_off(auth_client, monkeypatch):
    _enable(auth_client)
    auth_client.post("/api/auth/logout")
    monkeypatch.setattr(get_settings(), "owner_reset_code", "a-long-recovery-code-123")
    r = auth_client.post("/api/auth/owner-reset",
                         json={"code": "a-long-recovery-code-123", "new_password": "brand-new-password"})
    assert r.status_code == 200
    assert auth_client.get("/api/auth/status").json()["two_step_enabled"] is False


def test_owner_resets_team_member_two_step(auth_client):
    r = auth_client.post("/api/team/users", json={"username": "matthew", "password": "matthews-password"})
    member_id = r.json()["id"]
    auth_client.post("/api/auth/logout")
    auth_client.post("/api/auth/login", json={"username": "matthew", "password": "matthews-password"})
    secret = auth_client.post("/api/auth/two-step/setup", json={"password": "matthews-password"}).json()["secret"]
    auth_client.post("/api/auth/two-step/enable", json={"code": totp.code_at(secret)})
    auth_client.post("/api/auth/logout")
    t = _login(auth_client).json()  # owner has no two-step: straight in
    assert "two_step_required" not in t
    r = auth_client.delete(f"/api/team/users/{member_id}/two-step")
    assert r.status_code == 200 and r.json()["two_step_enabled"] is False
    auth_client.post("/api/auth/logout")
    r = auth_client.post("/api/auth/login", json={"username": "matthew", "password": "matthews-password"})
    assert "two_step_required" not in r.json()


def test_one_time_link_still_asks_for_code(auth_client):
    r = auth_client.post("/api/team/users", json={"username": "matthew", "password": "matthews-password"})
    member_id = r.json()["id"]
    auth_client.post("/api/auth/logout")
    auth_client.post("/api/auth/login", json={"username": "matthew", "password": "matthews-password"})
    secret = auth_client.post("/api/auth/two-step/setup", json={"password": "matthews-password"}).json()["secret"]
    auth_client.post("/api/auth/two-step/enable", json={"code": totp.code_at(secret)})
    auth_client.post("/api/auth/logout")
    _login(auth_client)
    link = auth_client.post(f"/api/team/users/{member_id}/link").json()["link_code"]
    auth_client.post("/api/auth/logout")
    r = auth_client.post("/api/auth/link", json={"token": link, "new_password": "another-password-1"})
    assert r.json()["two_step_required"] is True
    assert auth_client.get("/api/overview").status_code == 401


def test_totp_matches_rfc6238_vector():
    import base64
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp.code_at(secret, 59) == "287082"
    assert totp.code_at(secret, 1111111109) == "081804"


def test_export_never_contains_two_step_secrets(auth_client):
    secret, codes = _enable(auth_client)
    text = auth_client.get("/api/account/export").text
    assert secret not in text and "totp_secret" not in text and "recovery_codes" not in text
    assert not any(c in text for c in codes)
    for kind in ("xlsx", "docx"):
        r = auth_client.get(f"/api/account/export/{kind}")
        assert r.status_code == 200
        import io, zipfile
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:   # both are zip files with XML inside
            inside = b"".join(z.read(n) for n in z.namelist())
        assert secret.encode() not in inside and not any(c.encode() in inside for c in codes)
