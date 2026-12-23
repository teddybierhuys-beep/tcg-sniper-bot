"""The "Product volgen" window: paste a link (or several), the app fills in the rest.
Following itself is POST /api/simple/watch."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_platform_admin
from app.database.session import get_db
from app.models import ConnectionStatus, Product, ProductWatchlist, User
from app.services import following

router = APIRouter(prefix="/api/follow", tags=["follow"], dependencies=[Depends(get_current_user)])


class PreviewIn(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


@router.post("/preview")
def preview(body: PreviewIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """What the app makes of the pasted text. Changes nothing."""
    links = following.find_links(body.text)
    followed = dict(db.execute(select(ProductWatchlist.product_url, Product.name)
                               .join(Product, Product.id == ProductWatchlist.product_id)
                               .where(ProductWatchlist.is_active, Product.is_monitored,
                                      ProductWatchlist.product_url.in_(links))).all())
    items = []
    for url in links[:following.MAX_LINKS]:
        shop = following.shop_for(db, url)
        state, why = following.shop_state(shop) if shop else ("unknown", "Deze winkel staat nog niet in de app.")
        name = following.product_name(url)
        items.append({
            "url": url, "shop": shop.name if shop else None, "state": state, "explanation": why,
            "name": name, "language": following.card_language(name or ""), "followed_as": followed.get(url),
            "can_enable": user.workspace.is_platform and state in ("unknown", "manual"),
        })
    return {"items": items, "skipped": max(len(links) - following.MAX_LINKS, 0)}


class ShopFromLinkIn(BaseModel):
    url: str = Field(min_length=4, max_length=2000)
    terms_checked: bool = False   # "I read the shop's terms and they allow this"


@router.post("/shop", dependencies=[Depends(require_platform_admin)])
def shop_from_link(body: ShopFromLinkIn, db: Session = Depends(get_db)) -> dict:
    """Add the shop of a link when it is new, and switch on automatic checks once the terms are confirmed."""
    url = following.clean_link(body.url)
    if url is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Dit is geen geldige link.")
    shop = following.shop_for(db, url) or following.new_shop(db, url)
    if body.terms_checked:
        if shop.connection_status == ConnectionStatus.unsupported:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"Bij Winkels staat dat {shop.name} automatisch controleren niet toestaat.")
        following.allow_automatic(shop)
    db.commit()
    state, why = following.shop_state(shop)
    return {"shop_id": shop.id, "shop": shop.name, "state": state, "explanation": why}
