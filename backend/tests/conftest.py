import os
import tempfile
from pathlib import Path

# Point the app at a throwaway database BEFORE the app is imported.
_tmp = tempfile.mkdtemp()
# TEST_DATABASE_URL lets the suite run against PostgreSQL too (see docs/deployment.md).
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["SECRET_KEY"] = "test-secret"
os.environ["SCHEDULER_ENABLED"] = "false"

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.rate_limit import limiter  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import SessionLocal, engine  # noqa: E402
from app.database.tenancy import set_workspace  # noqa: E402
from app.models import Workspace  # noqa: E402
from app.main import app  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
PASSWORD = "correct-horse-battery"


def _migrate():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["database_url"] = os.environ["DATABASE_URL"]
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def fresh_db():
    """Every test starts from an empty, fully migrated database."""
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    _migrate()
    with SessionLocal() as session:   # the business that tests work in (the app owner's own)
        session.add(Workspace(id=1, name="Test shop", is_platform=True, plan="free"))
        session.commit()
        if engine.dialect.name == "postgresql":   # an explicit id does not move PostgreSQL's counter
            session.execute(text("SELECT setval(pg_get_serial_sequence('workspaces', 'id'), 1)"))
            session.commit()
    limiter.reset()
    yield


@pytest.fixture
def db():
    """A session scoped to workspace 1, like a request by someone logged in to that business."""
    with SessionLocal() as session:
        set_workspace(session, 1)
        yield session


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_client(client):
    r = client.post("/api/auth/setup", json={"username": "trainer", "password": PASSWORD})
    assert r.status_code == 201
    return client
