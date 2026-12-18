"""Terms, privacy statement and data processing agreement (texts in app/legal/*.md)."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/api/legal", tags=["legal"])
DOCS = {"voorwaarden", "privacy", "verwerkersovereenkomst"}
FOLDER = Path(__file__).resolve().parents[1] / "legal"


@router.get("/{name}")
def legal_text(name: str) -> dict:
    if name not in DOCS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Onbekend document")
    return {"name": name, "markdown": (FOLDER / f"{name}.md").read_text(encoding="utf-8")}
