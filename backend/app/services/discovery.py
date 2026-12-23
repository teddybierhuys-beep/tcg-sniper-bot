"""Discover new product pages through a shop's public sitemap.

A sitemap is the list of pages a shop publishes for automated readers (it is linked from its
robots.txt). When a new set arrives, its product pages usually appear there before or at launch.
We read it with the same polite client as the scanner (robots.txt, waiting between requests,
stopping at any bot check), keep only Pokémon TCG-looking pages, and alert on pages we have not
seen before. The very first read only records what exists (no flood of alerts).
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.base import AdapterError
from app.core.config import get_settings
from app.models import ConnectionStatus, DiscoveredPage, Shop
from app.scanners.http import PoliteClient
from app.services.alerts import alert_everyone

log = logging.getLogger(__name__)

_LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.I)
MAX_CHILD_SITEMAPS = 25
MAX_ALERTS_PER_RUN = 10
INCLUDE = ("pokemon", "pokémon")
TCG_WORDS = ("tcg", "booster", "elite-trainer", "etb", "kaart", "card", "collection", "display", "bundle", "blister",
             "tin", "deck", "premium", "box", "pack")
EXCLUDE = ("lego", "4d-", "bouwpuzzel", "knuffel", "pluche", "plush", "figuur", "figure", "puzzel", "pyjama",
           "rugzak", "beker", "lamp", "kostuum", "mega-construx", "nanoblock", "videogame", "nintendo-switch")


def is_tcg_page(url: str) -> bool:
    path = urlsplit(url).path.lower()
    return (any(w in path for w in INCLUDE) and any(w in path for w in TCG_WORDS)
            and not any(w in path for w in EXCLUDE))


def page_name(url: str) -> str:
    """A readable name from the last part of the link that has words in it: some shops put an article
    number behind the name (/p/pokemon-booster-box/9300000123/)."""
    parts = [re.sub(r"\.html?$", "", p) for p in unquote(urlsplit(url).path).split("/") if p]
    slug = next((p for p in reversed(parts) if re.search(r"[^\W\d_]{3,}", p)), parts[-1] if parts else "")
    slug = re.sub(r"(?<=\w)[-_]\d{6,}$|^\d{6,}[-_](?=\w)", "", slug)   # article number stuck to the name
    special = {"pokemon": "Pokémon", "tcg": "TCG", "etb": "ETB", "ex": "ex", "v": "V", "vmax": "VMAX", "vstar": "VSTAR"}
    words = [w for w in slug.replace("_", "-").split("-") if w]
    return " ".join(special.get(w.lower(), w if w.isdigit() else w.capitalize()) for w in words)[:200]


def read_sitemap(client: PoliteClient, url: str) -> list[str]:
    """All page URLs in a sitemap or sitemap index (follows a limited number of child sitemaps)."""
    text = client.get(url).text
    locs = _LOC.findall(text)
    if "<sitemapindex" in text[:2000].lower():
        pages: list[str] = []
        for child in locs[:MAX_CHILD_SITEMAPS]:
            try:
                pages += _LOC.findall(client.get(child).text)
            except AdapterError as e:
                log.info("Child sitemap skipped (%s): %s", child, e)
        return pages
    return locs


def eligible(shop: Shop) -> bool:
    return bool(shop.sitemap_url and shop.automation_permitted and shop.terms_checked_at and not shop.is_demo
                and shop.connection_status not in (ConnectionStatus.paused, ConnectionStatus.unsupported))


def discover_shop(db: Session, shop: Shop, client: PoliteClient) -> int:
    """Read the shop's sitemap and alert on new TCG pages. Returns the number of new pages."""
    host = urlsplit(shop.website).netloc.removeprefix("www.")
    urls = [u for u in read_sitemap(client, shop.sitemap_url)
            if urlsplit(u).netloc.removeprefix("www.") == host and is_tcg_page(u)]
    known = set(db.scalars(select(DiscoveredPage.url).where(DiscoveredPage.shop_id == shop.id)).all())
    first_run = not known and shop.sitemap_checked_at is None
    new = [u[:500] for u in dict.fromkeys(urls) if u[:500] not in known]
    alerts = 0
    for url in new:
        db.add(DiscoveredPage(shop_id=shop.id, url=url))
        if not first_run and alerts < MAX_ALERTS_PER_RUN:
            alerts += alert_everyone(db, category="new_page", key=f"new_page:{shop.id}:{url}"[:200], shop_id=shop.id, url=url,
                                title=f"Nieuw bij {shop.name}: {page_name(url)}",
                                body="Deze productpagina is net verschenen. De voorraad is nog niet bekend: "
                                     "bekijk hem en ga hem volgen om een melding te krijgen.")
    shop.sitemap_checked_at = datetime.now(timezone.utc)
    db.commit()
    if new:
        log.info("Discovery %s: %d new page(s)%s", shop.name, len(new), " (first read, no alerts)" if first_run else "")
    return 0 if first_run else len(new)


def discover_due(db: Session, client: PoliteClient, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    every = timedelta(minutes=get_settings().discovery_interval_minutes)
    total = 0
    for shop in db.scalars(select(Shop).where(Shop.sitemap_url.is_not(None))).all():
        last = shop.sitemap_checked_at
        last = last.replace(tzinfo=timezone.utc) if last and last.tzinfo is None else last
        if not eligible(shop) or (last and now - last < every):
            continue
        try:
            total += discover_shop(db, shop, client)
        except AdapterError as e:
            db.rollback()
            shop.sitemap_checked_at = now  # wait a full interval before trying again
            db.commit()
            log.warning("Sitemap of %s could not be read: %s", shop.name, e)
        except Exception:
            db.rollback()
            log.exception("Discovery crashed for %s", shop.name)
    return total
