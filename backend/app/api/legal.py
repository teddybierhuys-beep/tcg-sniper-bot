"""Terms, privacy statement and data processing agreement (texts in app/legal/*.md)."""
from fastapi import APIRouter, HTTPException, status

from app.services import terms

router = APIRouter(prefix="/api/legal", tags=["legal"])


@router.get("/{name}")
def legal_text(name: str) -> dict:
    if name not in terms.DOCS and name not in terms.WAITLIST_DOCS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Onbekend document")
    return {"name": name, "version": terms.TERMS_VERSION, "markdown": terms.text(name),
            "draft": bool(terms.missing_details())}
