"""Starter list of retailers. These are only *entries*: nothing here claims that
automatic monitoring works. Every shop starts as unverified/manual until its terms and
technical access have been checked (see docs/data-sources.md)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ConnectionStatus, MonitoringMethod, Shop

INTERTOYS_SITEMAP = "https://www.intertoys.nl/sitemap_11601.xml"
INTERTOYS_NOTES = (
    "robots.txt bekeken op 16-12-2026: productpagina's (www.intertoys.nl/<productnaam>) mogen automatisch gelezen "
    "worden. Zoeken, winkelwagen, afrekenen en accountpagina's niet, en die opent de app ook nooit. "
    "Sitemap: " + INTERTOYS_SITEMAP + ". Lees zelf de voorwaarden voordat je automatisch controleren aanzet. "
    "Kopen doe je altijd zelf, binnen het maximum per klant.")

KNOWN_SHOPS = [
    dict(name="Intertoys", website="https://www.intertoys.nl", country="NL",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unverified,
         sitemap_url=INTERTOYS_SITEMAP,
         terms_notes=INTERTOYS_NOTES),
    dict(name="Pokémon Center", website="https://www.pokemoncenter.com", country="EU",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unsupported,
         terms_notes="Heeft sterke robotbeveiliging en annuleert bestellingen van bots en doorverkopers. "
                     "Controleer deze winkel dus altijd zelf."),
    dict(name="bol.com", website="https://www.bol.com", country="NL",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unverified,
         terms_notes="Nog niet nagekeken. bol.com heeft een partnerprogramma dat misschien gebruikt mag worden."),
    dict(name="Dreamland", website="https://www.dreamland.be", country="BE",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unverified,
         terms_notes="Voorwaarden en robots.txt nog niet nagekeken."),
]


# The starter notes used to be in English. Shops that still have exactly that text get the Dutch one.
OLD_NOTES_START = ("robots.txt checked 2026-12-16: product pages", "Uses strong anti-bot protection and has cancelled orders",
                   "Not yet checked. bol.com has a partner/affiliate API", "Terms and robots.txt not yet checked.")


def translate_starter_notes(db: Session) -> None:
    notes = {d["name"]: d["terms_notes"] for d in KNOWN_SHOPS}
    for shop in db.scalars(select(Shop).where(Shop.name.in_(notes))):
        if shop.terms_notes and shop.terms_notes.startswith(OLD_NOTES_START):
            shop.terms_notes = notes[shop.name]
    db.commit()


def add_known_shops(db: Session) -> list[str]:
    existing = {n.lower() for n in db.scalars(select(Shop.name))}
    added = []
    for data in KNOWN_SHOPS:
        if data["name"].lower() not in existing:
            db.add(Shop(**data))
            added.append(data["name"])
    db.commit()
    return added
