from urllib.parse import urlsplit

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Shop, User
from app.scanners.http import same_site


def get_or_404(db: Session, model, obj_id: int, label: str):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label} niet gevonden. Vernieuw de pagina.")
    return obj


def conflict(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


def may_edit(user: User, row) -> bool:
    """Shared rows (catalogue, observations) are changed by the app owner only; a business may always
    change the rows it added itself."""
    if row.workspace_id is None:
        return user.workspace.is_platform
    return row.workspace_id == user.workspace_id


def require_edit(user: User, row) -> None:
    if not may_edit(user, row):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Dit is gedeeld met alle bedrijven en wordt beheerd door de beheerder van de app. "
                            "Neem contact op als er iets niet klopt.")


def check_shop_url(shop: Shop, url: str | None) -> None:
    """A product link must point to the shop's own website: the scanner opens this address, so any
    other address could make our server visit places it should not."""
    if url and not (urlsplit(url).scheme in ("http", "https") and same_site(url, shop.website)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"Deze link hoort niet bij {shop.name}. Plak de link van de productpagina op {shop.website}.")
