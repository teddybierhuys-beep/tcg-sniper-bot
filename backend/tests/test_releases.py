from datetime import date, datetime, timedelta, timezone

from app.models import ReleaseSchedule, ScheduleStatus
from app.services.releases import activate_due, default_monitoring_start


def test_default_start_is_day_before_midnight_amsterdam():
    start = default_monitoring_start(date(2027, 1, 22))
    assert start == datetime(2027, 1, 20, 23, 0, tzinfo=timezone.utc)  # 21 Jan 00:00 CET


def _release_with_products(c, days=10):
    s = c.post("/api/sets", json={"name": "Future", "code": "F1", "language": "EN",
                                  "release_date": str(date.today() + timedelta(days=days))}).json()
    shop = c.post("/api/shops", json={"name": "Shop", "website": "https://shop.example", "country": "NL"}).json()
    chosen = c.post("/api/products", json={"name": "ETB", "language": "EN", "set_id": s["id"], "monitor_on_release": True}).json()
    other = c.post("/api/products", json={"name": "Tin", "language": "EN", "set_id": s["id"]}).json()
    c.post(f"/api/products/{chosen['id']}/watchlists", json={"shop_id": shop["id"], "is_active": False})
    return s, chosen, other


def test_releases_list(auth_client):
    s, chosen, _ = _release_with_products(auth_client)
    [r] = auth_client.get("/api/releases").json()
    assert r["set_id"] == s["id"] and r["days_until"] == 10 and len(r["products"]) == 2
    assert r["schedule"]["status"] == "planned"


def test_auto_activation_only_selected_products(auth_client, db):
    s, chosen, other = _release_with_products(auth_client)
    assert activate_due(db) == []  # not yet due
    sched = db.query(ReleaseSchedule).filter_by(set_id=s["id"]).one()
    sched.monitoring_start_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    assert activate_due(db) == [sched.id]
    assert activate_due(db) == []  # never twice
    assert auth_client.get(f"/api/products/{chosen['id']}").json()["is_monitored"] is True
    assert auth_client.get(f"/api/products/{chosen['id']}").json()["watchlists"][0]["is_active"] is True
    assert auth_client.get(f"/api/products/{other['id']}").json()["is_monitored"] is False


def test_paused_schedule_never_auto_activates(auth_client, db):
    s, chosen, _ = _release_with_products(auth_client)
    auth_client.post(f"/api/releases/{s['id']}/pause")
    sched = db.query(ReleaseSchedule).filter_by(set_id=s["id"]).one()
    sched.monitoring_start_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    assert activate_due(db) == []
    r = auth_client.post(f"/api/releases/{s['id']}/resume").json()
    assert r["activated"] is True


def test_manual_activate_and_schedule_update(auth_client):
    s, chosen, _ = _release_with_products(auth_client)
    start = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    r = auth_client.put(f"/api/releases/{s['id']}/schedule",
                        json={"monitoring_start_at": start, "auto_activate": False, "notify_days_before": 14})
    assert r.json()["schedule"]["auto_activate"] is False and r.json()["release_soon"] is True
    assert auth_client.post(f"/api/releases/{s['id']}/activate").json()["activated_products"] == 1
    assert auth_client.get(f"/api/products/{chosen['id']}").json()["is_monitored"] is True


def test_quick_patch_from_planner(auth_client):
    s, chosen, _ = _release_with_products(auth_client)
    r = auth_client.patch(f"/api/products/{chosen['id']}", json={"target_price_cents": 4999, "max_quantity": 3})
    assert r.json()["target_price_cents"] == 4999 and r.json()["max_quantity"] == 3
    assert auth_client.patch(f"/api/products/{chosen['id']}", json={"max_price_cents": 100}).status_code == 422


def test_migration_from_phase1_keeps_rows(tmp_path):
    """Upgrading a Phase 1 database with existing products must not fail."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from tests.conftest import BACKEND
    url = f"sqlite:///{tmp_path}/old.db"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "abb728e826f1")
    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text("INSERT INTO products (name, language, priority, is_monitored, is_demo, created_at, updated_at) "
                          "VALUES ('Old', 'EN', 3, 0, 0, '2026-01-01', '2026-01-01')"))
    command.upgrade(cfg, "head")
    with eng.connect() as conn:
        assert conn.execute(text("SELECT name, monitor_on_release FROM products")).one() == ("Old", 0)
