"""Everything around "Product volgen": understand what someone pasted, so they don't have to fill it in.

A pasted text can hold one or more links, also with other words around them (as phones share them).
From each link we take the shop, a readable product name and the card language. Nothing is opened
here: the scanner reads the page itself at its next turn, within the shop's rules.
"""
import ipaddress
import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ConnectionStatus, MonitoringMethod, Shop
from app.scanners.http import same_site
from app.scanners.runner import scanner_state
from app.services import search_words
from app.services.discovery import page_name
from app.services.product_search import tokenize

MAX_LINKS = 25
MAX_URL = 500   # length of the database column
_LINK = re.compile(r"(?:https?://|(?<![\w@./-])(?:[a-z0-9-]+\.)+[a-z]{2,}/)[^\s<>\"']*", re.I)
_TRACKING = re.compile(r"^(utm_.*|gclid|gbraid|wbraid|fbclid|msclkid|ttclid|igshid|srsltid|mc_cid|mc_eid|_gl|_ga)$", re.I)
_LANGUAGE_WORDS = {w: code for code, names in search_words.LANGUAGES.items() for w in names}
_COUNTRIES = {"nl": "NL", "be": "BE", "de": "DE", "fr": "FR", "uk": "GB", "at": "AT", "it": "IT", "es": "ES",
              "lu": "LU", "pl": "PL"}


def clean_link(raw: str) -> str | None:
    """The same page always gives the same link: https, without tracking codes. None = not a usable link."""
    raw = raw.strip().rstrip(".,;:!?)]}")
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or "." not in host or parts.username is not None:
        return None
    try:
        ipaddress.ip_address(host)
        return None   # a shop has a name, not a bare address
    except ValueError:
        pass
    if port not in (None, 80, 443):
        return None
    query = parts.query
    pairs = parse_qsl(query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if not _TRACKING.match(k)]
    if len(kept) != len(pairs):   # otherwise leave it exactly as the shop wrote it
        query = urlencode(kept)
    return urlunsplit(("https", host, parts.path or "/", query, ""))


def find_links(text: str) -> list[str]:
    """Every different link in a pasted text, in order."""
    found = (clean_link(m) for m in _LINK.findall(text))
    return list(dict.fromkeys(u for u in found if u))


def product_name(url: str) -> str | None:
    """A readable name from the link, or None when the link only holds a number."""
    name = page_name(url)
    return name if re.search(r"[^\W\d_]{3,}", name) else None


def card_language(name: str) -> str:
    """The card language when the name says so ("japanese booster box"), otherwise English."""
    return next((_LANGUAGE_WORDS[t] for t in tokenize(name) if t in _LANGUAGE_WORDS), "EN")


def shop_for(db: Session, url: str) -> Shop | None:
    return next((s for s in db.scalars(select(Shop).where(Shop.is_demo.is_(False)).order_by(Shop.id))
                 if same_site(url, s.website)), None)


def shop_state(shop: Shop) -> tuple[str, str]:
    """(state, explanation) of a shop for someone who wants to follow a product there.
    automatic = the app checks it | stopped = normally yes, but not now | manual = not (yet) switched on
    | refused = the shop does not allow it."""
    if shop.connection_status == ConnectionStatus.unsupported or shop.monitoring_method == MonitoringMethod.unsupported:
        return "refused", f"{shop.name} staat automatisch controleren niet toe. Je krijgt hier geen meldingen; kijk zelf via de link."
    state, _why = scanner_state(shop)
    if state in ("active", "waiting"):
        return "automatic", f"De app controleert {shop.name} vanzelf."
    if state in ("paused", "error"):
        return "stopped", f"De controle van {shop.name} staat nu stil. Zodra die weer loopt, wordt dit product meegenomen."
    return "manual", f"{shop.name} wordt nog niet automatisch gecontroleerd. Je krijgt hier nog geen meldingen."


def allow_automatic(shop: Shop) -> None:
    """The app owner confirmed that the shop's terms allow automatic checks: start at the next tick."""
    shop.adapter_key = shop.adapter_key or "structured_data"
    if shop.monitoring_method == MonitoringMethod.manual:
        shop.monitoring_method = MonitoringMethod.public_page
    shop.terms_checked_at = datetime.now(timezone.utc)
    shop.automation_permitted = True
    if shop.connection_status in (ConnectionStatus.error, ConnectionStatus.paused):
        shop.connection_status = ConnectionStatus.unverified
        shop.consecutive_failures = 0
    shop.next_scan_at = None


def new_shop(db: Session, url: str) -> Shop:
    """A shop made from a product link. Automatic checks stay off until the terms are confirmed."""
    host = urlsplit(url).hostname.removeprefix("www.")
    labels = host.split(".")
    name = labels[-3] if len(labels) > 2 and len(labels[-2]) <= 3 else labels[-2]   # shop.co.uk -> shop
    name = name.replace("-", " ").title()
    if db.scalar(select(Shop.id).where(func.lower(Shop.name) == name.lower())):
        name = host
    if db.scalar(select(Shop.id).where(func.lower(Shop.name) == name.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Er is al een winkel met de naam {name}. Pas die aan bij Winkels.")
    shop = Shop(name=name[:120], website=f"https://{urlsplit(url).hostname}", country=_COUNTRIES.get(labels[-1], "EU"),
                monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unverified)
    db.add(shop)
    return shop
