"""Starter list of retailers. These are only *entries*: nothing here claims that
automatic monitoring works. Every shop starts as unverified/manual until its terms and
technical access have been checked (see docs/data-sources.md)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ConnectionStatus, MonitoringMethod, Shop

INTERTOYS_SITEMAP = "https://www.intertoys.nl/sitemap_11601.xml"
INTERTOYS_NOTES = (
    "robots.txt checked 2026-12-16: product pages (www.intertoys.nl/<product-name>) may be read by automated "
    "readers; /p/, /c/, search, cart, checkout and account pages may not, and the app never opens those. "
    "Sitemap: " + INTERTOYS_SITEMAP + ". Terms of use: check them yourself before switching on automatic checks. "
    "Buying is always done by hand; respect Intertoys' limit per customer.")

KNOWN_SHOPS = [
    dict(name="Intertoys", website="https://www.intertoys.nl", country="NL",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unverified,
         sitemap_url=INTERTOYS_SITEMAP,
         terms_notes=INTERTOYS_NOTES),
    dict(name="Pokémon Center", website="https://www.pokemoncenter.com", country="EU",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unsupported,
         terms_notes="Uses strong anti-bot protection and has cancelled orders linked to bots/resellers. "
                     "Manual-link workflow only: no automated scanning or cart preparation."),
    dict(name="bol.com", website="https://www.bol.com", country="NL",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unverified,
         terms_notes="Not yet checked. bol.com has a partner/affiliate API that may be a permitted data source."),
    dict(name="Dreamland", website="https://www.dreamland.be", country="BE",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unverified,
         terms_notes="Terms and robots.txt not yet checked."),
]


def add_known_shops(db: Session) -> list[str]:
    existing = {n.lower() for n in db.scalars(select(Shop.name))}
    added = []
    for data in KNOWN_SHOPS:
        if data["name"].lower() not in existing:
            db.add(Shop(**data))
            added.append(data["name"])
    db.commit()
    return added
