"""Starter list of retailers. These are only *entries*: nothing here claims that
automatic monitoring works. Every shop starts as unverified/manual until its terms and
technical access have been checked (see docs/data-sources.md)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ConnectionStatus, MonitoringMethod, Shop

KNOWN_SHOPS = [
    dict(name="Intertoys", website="https://www.intertoys.nl", country="NL",
         monitoring_method=MonitoringMethod.manual, connection_status=ConnectionStatus.unverified,
         terms_notes="Terms and robots.txt not yet checked. Use manual product links until verified."),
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
