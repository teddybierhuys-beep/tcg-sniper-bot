"""Idempotent start-up data: the settings row and the built-in product categories."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProductCategory, UserSettings

BUILTIN_CATEGORIES = [
    "Booster box", "Elite Trainer Box", "Booster bundle", "Booster pack",
    "Collection box", "Special collection", "Tin", "Other",
]


def get_or_create_settings(db: Session) -> UserSettings:
    row = db.get(UserSettings, 1)
    if row is None:
        row = UserSettings(id=1)
        db.add(row)
        db.commit()
    return row


def ensure_builtin_data(db: Session) -> None:
    get_or_create_settings(db)
    existing = set(db.scalars(select(ProductCategory.name)))
    for name in BUILTIN_CATEGORIES:
        if name not in existing:
            db.add(ProductCategory(name=name, is_builtin=True))
    db.commit()
