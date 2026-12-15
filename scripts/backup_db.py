"""Make a safe copy of the SQLite database into backend/backups/.

Usage (from the project folder):  backend/.venv/bin/python scripts/backup_db.py
Uses SQLite's own backup function, so it is safe while the app is running.
For PostgreSQL in production, use pg_dump instead (see README).
"""
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402

url = get_settings().database_url
if not url.startswith("sqlite:///"):
    sys.exit("This script only backs up SQLite. Use pg_dump for PostgreSQL.")
db_path = Path(url.removeprefix("sqlite:///"))
if not db_path.is_absolute():
    db_path = BACKEND / db_path
if not db_path.exists():
    sys.exit(f"Database not found: {db_path}")

backups = BACKEND / "backups"
backups.mkdir(exist_ok=True)
target = backups / f"pokemon_sniper_{datetime.now():%Y%m%d_%H%M%S}.db"
with sqlite3.connect(db_path) as src, sqlite3.connect(target) as dst:
    src.backup(dst)
print(f"Backup written to {target}")
