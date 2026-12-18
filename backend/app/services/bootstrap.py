"""Idempotent start-up data and per-workspace defaults."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.tenancy import current_workspace
from app.models import ProductCategory, UserSettings

BUILTIN_CATEGORIES = [
    "Booster box", "Elite Trainer Box", "Booster bundle", "Booster pack",
    "Collection box", "Special collection", "Tin", "Other",
]


def get_or_create_settings(db: Session) -> UserSettings:
    """The settings of the workspace this session is scoped to (one row per workspace)."""
    wid = current_workspace(db)
    if wid is None:
        raise RuntimeError("get_or_create_settings needs a session scoped to a workspace")
    row = db.scalar(select(UserSettings).where(UserSettings.workspace_id == wid))
    if row is None:
        row = UserSettings(workspace_id=wid)
        db.add(row)
        db.commit()
    return row


def ensure_builtin_data(db: Session) -> None:
    existing = set(db.scalars(select(ProductCategory.name)))
    for name in BUILTIN_CATEGORIES:
        if name not in existing:
            db.add(ProductCategory(name=name, is_builtin=True))
    db.commit()
