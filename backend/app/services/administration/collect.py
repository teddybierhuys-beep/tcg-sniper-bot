"""Collects everything one business keeps in the app, ready to be written to Excel or Word.

- Needs a session scoped to the workspace (see app/database/tenancy.py), so it can only see that
  business's rows.
- Names of shared things (products, shops, sets) are written out: the files must stay readable
  without the app.
- Every table with business data must be covered: COVERED lists them and a test checks it, so a
  new table can't be forgotten.
- Demo rows are fictional and are left out. Secrets (password hashes, the Whatnot token) never go in.
- Dates are converted to the business's own time zone; months and years are counted in that zone.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AcquisitionPlan, AcquisitionPlanLine, BudgetAllocation, BudgetScope, DealRecord, Feedback, Notification, PokemonSet,
    Product, ProductPlan, ProductWatchlist, PurchaseHistory, PurchasePreparation, ReleaseSchedule, SaleRecord, SalesPlatform, Shop,
    SupplierLead, SupplierQuote, TermsAcceptance, User, WhatnotConnection, WhatnotLink, WhatnotListing,
    WhatnotOrderItem, Workspace,
)
from app.services.bootstrap import get_or_create_settings
from app.services.inventory import current_value, sale_profit, unit_cost

COVERED = {m.__tablename__ for m in (
    AcquisitionPlan, AcquisitionPlanLine, BudgetAllocation, DealRecord, Feedback, Notification, ProductPlan, ProductWatchlist,
    PurchaseHistory, PurchasePreparation, ReleaseSchedule, SaleRecord, SalesPlatform, SupplierLead, SupplierQuote,
    TermsAcceptance, User, WhatnotConnection, WhatnotLink, WhatnotListing, WhatnotOrderItem)} | {"user_settings"}

# Dutch words for the codes stored in the database. An unknown code is shown as it is.
WORDS = {
    "platform": {"whatnot": "Whatnot", "cardmarket": "Cardmarket", "ebay": "eBay", "vinted": "Vinted",
                 "marktplaats": "Marktplaats", "local": "Lokaal", "other": "Anders", "own_shop": "Eigen webshop"},
    "purchase": {"detected": "Gevonden", "evaluating": "Wordt gecontroleerd", "ready_for_review": "Klaar om te bekijken",
                 "cart_prepared": "In winkelwagen", "user_confirmed": "Bevestigd", "ordered": "Besteld",
                 "failed": "Mislukt", "cancelled": "Geannuleerd"},
    "plan": {"draft": "Concept", "confirmed": "Bevestigd", "cancelled": "Geannuleerd"},
    "strategy": {"cheapest": "Goedkoopste", "fewest_shops": "Zo min mogelijk winkels"},
    "supplier": {"lead": "Gevonden", "contacted": "Benaderd", "applied": "Aangevraagd", "approved": "Goedgekeurd",
                 "rejected": "Afgewezen"},
    "decision": {"bought": "Gekocht", "skipped": "Overgeslagen", "watching": "In de gaten houden"},
    "score": {"excellent": "Uitstekend", "interesting": "Interessant", "neutral": "Neutraal", "risky": "Risicovol",
              "not_profitable": "Niet winstgevend", "insufficient_data": "Te weinig gegevens"},
    "scope": {"set": "Set", "product": "Product", "shop": "Winkel"},
    "schedule": {"planned": "Gepland", "active": "Actief", "paused": "Gepauzeerd"},
    "whatnot": {"booked": "Verwerkt als verkoop", "waiting": "Wacht op betaling", "needs_link": "Product nog koppelen",
                "no_stock": "Te weinig voorraad", "cancelled": "Geannuleerd", "other_currency": "Andere valuta"},
    "alert": {"restock": "Weer op voorraad", "new_listing": "Nieuw in winkel", "price_drop": "Prijsdaling",
              "opportunity": "Kans", "release": "Release", "new_page": "Nieuwe productpagina"},
    "feedback": {"idea": "Idee", "problem": "Probleem", "question": "Vraag", "other": "Anders"},
    "feedback_status": {"new": "Nieuw", "planned": "Gepland", "done": "Afgehandeld"},
    "basis": {"market": "Verkoopprijzen laatste 30 dagen", "estimate": "Eigen schatting", "unknown": "Onbekend"},
    "account_plan": {"trial": "Proefperiode", "basic": "Basis", "pro": "Plus", "max": "Max", "free": "Gratis"},
    "account_status": {"active": "Actief", "past_due": "Betaling mislukt", "cancelled": "Opgezegd"},
}


def word(kind: str, value) -> str | None:
    value = getattr(value, "value", value)
    return None if value is None else WORDS[kind].get(value, value)


@dataclass
class Column:
    title: str
    # text | int | money (cents) | date | datetime | pct | bool | value (each cell shown by its own type)
    kind: str = "text"
    total: bool = False   # add this column up at the bottom of the sheet


@dataclass
class Section:
    title: str            # also the name of the Excel tab (at most 31 characters)
    about: str
    columns: list[Column]
    rows: list[list] = field(default_factory=list)


@dataclass
class Figures:
    """Money totals of a group of sales and purchases (cents)."""
    spent: int = 0
    units_bought: int = 0
    units_sold: int = 0
    revenue: int = 0
    selling_costs: int = 0
    cost_basis: int = 0
    profit: int = 0

    def add_lot(self, lot: PurchaseHistory) -> None:
        self.spent += lot.total_cents
        self.units_bought += lot.quantity

    def add_sale(self, sale: SaleRecord, result: dict) -> None:
        self.units_sold += sale.quantity
        self.revenue += result["revenue_cents"]
        self.selling_costs += result["selling_costs_cents"]
        self.cost_basis += result["cost_basis_cents"]
        self.profit += result["profit_cents"]


@dataclass
class Administration:
    business: str
    made_at: datetime
    first_date: date | None
    last_date: date | None
    total: Figures
    stock_units: int
    stock_cost: int
    stock_value: int | None          # None = no product in stock has a known value
    stock_units_without_value: int
    demo_left_out: int
    sections: list[Section]

    @property
    def notes(self) -> list[tuple[str, str]]:
        if not self.demo_left_out:
            return NOTES
        return [*NOTES, ("Voorbeeldgegevens", f"{self.demo_left_out} voorbeeldregels (demo) zijn weggelaten, omdat ze "
                                              "niet echt zijn.")]

    def section(self, title: str) -> Section:
        return next(s for s in self.sections if s.title == title)


NOTES = [   # (subject, explanation)
    ("Btw en facturen", "Alle bedragen staan zoals ze in de app zijn ingevuld of opgehaald. De app houdt geen btw apart "
                        "bij en bewaart geen facturen of bonnetjes."),
    ("Winst", "Verkoopprijs min verkoopkosten (platform, verzending, overig) min wat je zelf voor het product betaalde, "
              "inclusief verzendkosten van de inkoop."),
    ("Whatnot-kosten", "Kosten van verkopen die via de Whatnot-koppeling binnenkwamen zijn een schatting. De echte "
                       "kosten staan in je uitbetalingsoverzicht van Whatnot."),
    ("Waarde van je voorraad", "Een schatting op het moment van downloaden."),
    ("Bewaren", "Dit bestand vervangt je boekhouding niet. Bewaar het goed: in Nederland moet je je administratie "
                "meestal minstens 7 jaar bewaren."),
]


def collect(db: Session, workspace: Workspace) -> Administration:
    settings = get_or_create_settings(db)
    try:
        tz = ZoneInfo(settings.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo("Europe/Amsterdam")

    def local(dt: datetime | None) -> datetime | None:
        if dt is None:
            return None
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(tz).replace(tzinfo=None, microsecond=0)

    products = {p.id: p for p in db.execute(select(Product.id, Product.name, Product.language))}
    shops = dict(db.execute(select(Shop.id, Shop.name)).all())
    sets = dict(db.execute(select(PokemonSet.id, PokemonSet.name)).all())

    def product(pid: int | None) -> str | None:
        return products[pid].name if pid in products else None

    def language(pid: int | None) -> str | None:
        return products[pid].language if pid in products else None

    demo_left_out = 0

    def rows(model, *order) -> list:
        """All rows of this business, without demo rows."""
        nonlocal demo_left_out
        found = db.scalars(select(model).order_by(*order, model.id)).all()
        real = [r for r in found if not getattr(r, "is_demo", False)]
        demo_left_out += len(found) - len(real)
        return real

    users = {u.id: u for u in rows(User)}
    lots = rows(PurchaseHistory, PurchaseHistory.ordered_at)
    lot_by_id = {lot.id: lot for lot in lots}
    sales = [s for s in rows(SaleRecord, SaleRecord.sold_at) if s.lot_id in lot_by_id]
    sold: dict[int, int] = defaultdict(int)

    total = Figures()
    by_year: dict[str, Figures] = defaultdict(Figures)
    by_month: dict[str, Figures] = defaultdict(Figures)
    by_platform: dict[str, Figures] = defaultdict(Figures)
    by_product: dict[int, Figures] = defaultdict(Figures)

    purchase_rows = []
    for lot in lots:
        when = local(lot.ordered_at)
        for f in (total, by_year[f"{when:%Y}"], by_month[f"{when:%Y-%m}"], by_product[lot.product_id]):
            f.add_lot(lot)
        purchase_rows.append([
            lot.id, when, product(lot.product_id), language(lot.product_id), shops.get(lot.shop_id), lot.quantity,
            lot.unit_price_cents, lot.shipping_cents, lot.total_cents, lot.order_reference, lot.location, lot.notes])

    sale_rows = []
    for s in sales:
        lot = lot_by_id[s.lot_id]
        r, when, platform = sale_profit(s, lot), local(s.sold_at), word("platform", s.platform)
        sold[lot.id] += s.quantity
        for f in (total, by_year[f"{when:%Y}"], by_month[f"{when:%Y-%m}"], by_platform[platform],
                  by_product[lot.product_id]):
            f.add_sale(s, r)
        sale_rows.append([
            s.id, when, product(lot.product_id), language(lot.product_id), platform, s.quantity, s.sale_price_cents,
            r["revenue_cents"], s.fees_cents, s.shipping_cost_cents, s.other_costs_cents, r["cost_basis_cents"],
            r["profit_cents"], s.reference, lot.id, s.notes])

    stock_rows, values, no_value = [], [], 0
    value_cache: dict[int, dict] = {}
    for lot in lots:
        left = lot.quantity - sold[lot.id]
        if left <= 0:
            continue
        if lot.product_id not in value_cache:
            value_cache[lot.product_id] = current_value(db, db.get(Product, lot.product_id))
        v = value_cache[lot.product_id]
        unit, basis = v["unit_value_cents"], v["basis"]
        if v["includes_demo"]:   # never value real stock with fictional prices
            unit, basis = None, "unknown"
        if unit is None:
            no_value += left
        else:
            values.append(unit * left)
        cost = unit_cost(lot)
        stock_rows.append([
            product(lot.product_id), language(lot.product_id), left, round(cost), round(cost * left), unit,
            None if unit is None else unit * left, word("basis", basis), lot.location, local(lot.ordered_at),
            shops.get(lot.shop_id), lot.id])
    stock_rows.sort(key=lambda r: (r[0] or "").lower())

    def money(title: str, total: bool = True) -> Column:
        return Column(title, "money", total)

    period = [Column("Ingekocht (stuks)", "int", True), money("Uitgegeven aan inkoop"),
              Column("Verkocht (stuks)", "int", True), money("Omzet"), money("Verkoopkosten"),
              money("Inkoopwaarde van verkochte producten"), money("Winst op verkopen")]

    def figures(f: Figures) -> list:
        return [f.units_bought, f.spent, f.units_sold, f.revenue, f.selling_costs, f.cost_basis, f.profit]

    text, num, day, moment, yes_no, pct = (lambda t: Column(t), lambda t: Column(t, "int"), lambda t: Column(t, "date"),
                                           lambda t: Column(t, "datetime"), lambda t: Column(t, "bool"),
                                           lambda t: Column(t, "pct"))

    def qty(title: str) -> Column:
        return Column(title, "int", True)

    sections = [
        Section("Per jaar", "Inkoop, verkoop en winst per kalenderjaar.", [text("Jaar"), *period],
                [[k, *figures(f)] for k, f in sorted(by_year.items())]),
        Section("Per maand", "Inkoop, verkoop en winst per maand.", [text("Maand"), *period],
                [[k, *figures(f)] for k, f in sorted(by_month.items())]),
        Section("Per platform", "Wat je per verkoopplatform verkocht en overhield.",
                [text("Platform"), *period[2:]],
                [[k, *figures(f)[2:]] for k, f in sorted(by_platform.items(), key=lambda x: -x[1].revenue)]),
        Section("Per product", "Inkoop, verkoop en winst per product.", [text("Product"), text("Taal"), *period],
                [[product(k), language(k), *figures(f)]
                 for k, f in sorted(by_product.items(), key=lambda x: (product(x[0]) or "").lower())]),
        Section("Voorraad", "Wat je nu nog hebt liggen.",
                [text("Product"), text("Taal"), qty("Aantal over"), money("Kostprijs per stuk", False),
                 money("Kostprijs totaal"), money("Geschatte waarde per stuk", False), money("Geschatte waarde totaal"),
                 text("Waarde gebaseerd op"), text("Bewaarplek"), day("Gekocht op"), text("Winkel"), num("Inkoopnr.")],
                stock_rows),
        Section("Inkopen", "Alles wat je hebt ingekocht.",
                [num("Inkoopnr."), day("Datum"), text("Product"), text("Taal"), text("Winkel"), qty("Aantal"),
                 money("Prijs per stuk", False), money("Verzendkosten"), money("Totaal betaald"), text("Bestelnummer"),
                 text("Bewaarplek"), text("Notities")], purchase_rows),
        Section("Verkopen", "Alles wat je hebt verkocht, met kosten en winst per verkoop.",
                [num("Verkoopnr."), day("Datum"), text("Product"), text("Taal"), text("Platform"), qty("Aantal"),
                 money("Prijs per stuk", False), money("Omzet"), money("Platformkosten"), money("Verzendkosten"),
                 money("Overige kosten"), money("Inkoopwaarde"), money("Winst"), text("Referentie"), num("Inkoopnr."),
                 text("Notities")], sale_rows),
        Section("Leveranciers", "Je leveranciers en hun voorwaarden.",
                [text("Naam"), text("Status"), text("Website"), text("Land"), text("E-mail"), text("Telefoon"),
                 text("Eisen"), text("Producten"), text("Minimale bestelling"), text("Verzending"),
                 yes_no("Gecontroleerd"), day("Gecontroleerd op"), text("Bron"), text("Notities")],
                [[s.name, word("supplier", s.status), s.website, s.country, s.contact_email, s.contact_phone,
                  s.business_requirements, s.product_categories, s.minimum_order, s.shipping_conditions, s.verified,
                  s.last_verified_at, s.source_url, s.notes] for s in rows(SupplierLead, SupplierLead.name)]),
    ]
    suppliers = dict(db.execute(select(SupplierLead.id, SupplierLead.name)).all())
    plans = {p.id: p for p in rows(AcquisitionPlan, AcquisitionPlan.created_at)}
    scope_names = {BudgetScope.set: sets.get, BudgetScope.product: product, BudgetScope.shop: shops.get}
    connections = rows(WhatnotConnection)

    def username(uid: int | None) -> str | None:
        return users[uid].username if uid in users else None

    sections += [
        Section("Offertes", "Prijzen die leveranciers je gaven.",
                [text("Leverancier"), text("Omschrijving"), text("Product"), money("Prijs per stuk", False),
                 num("Minimaal aantal"), money("Verzendkosten", False), day("Ontvangen"), day("Geldig tot"),
                 yes_no("Doorverkoop toegestaan"), text("Notities")],
                [[suppliers.get(q.supplier_id), q.description, product(q.product_id), q.unit_price_cents,
                  q.minimum_quantity, q.shipping_cents, q.received_at, q.valid_until, q.resale_permitted, q.notes]
                 for q in rows(SupplierQuote, SupplierQuote.supplier_id)]),
        Section("Aankopen voorbereid", "Aankopen die je in de app hebt voorbereid, ook als je niet hebt gekocht.",
                [num("Nr."), moment("Gemaakt"), text("Product"), text("Winkel"), num("Aantal"),
                 money("Prijs per stuk", False), money("Verzendkosten", False), money("Totaal", False),
                 money("Verwachte winst", False), num("Score"), text("Status"), moment("Gecontroleerd"),
                 moment("Bevestigd"), moment("Besteld"), text("Bestelnummer"), num("Inkoopplan nr."), text("Link"),
                 text("Opmerking"), text("Controles")],
                [[p.id, local(p.created_at), product(p.product_id), shops.get(p.shop_id), p.quantity,
                  p.unit_price_cents, p.shipping_cents, p.total_cents, p.expected_profit_cents, p.opportunity_score,
                  word("purchase", p.status), local(p.checked_at), local(p.confirmed_at), local(p.ordered_at),
                  p.order_reference, p.acquisition_plan_id, p.product_url, p.status_note, _flat(p.checks)]
                 for p in rows(PurchasePreparation, PurchasePreparation.created_at)]),
        Section("Inkoopplannen", "Plannen om een product bij meerdere winkels te kopen.",
                [num("Nr."), moment("Gemaakt"), text("Product"), num("Gewenst aantal"), text("Strategie"),
                 text("Status"), text("Notities"), text("Samenvatting")],
                [[p.id, local(p.created_at), product(p.product_id), p.desired_quantity, word("strategy", p.strategy),
                  word("plan", p.status), p.notes, _flat(p.summary)] for p in plans.values()]),
        Section("Inkoopplan regels", "Per inkoopplan: hoeveel bij welke winkel.",
                [num("Inkoopplan nr."), text("Product"), text("Winkel"), num("Gepland"), num("Bevestigd"),
                 money("Prijs per stuk", False), money("Verzendkosten", False), num("Maximum"), text("Reden maximum")],
                [[x.plan_id, product(plans[x.plan_id].product_id), shops.get(x.shop_id), x.planned_quantity,
                  x.confirmed_quantity, x.unit_price_cents, x.shipping_cents, x.limit_quantity, x.limit_reason]
                 for x in rows(AcquisitionPlanLine, AcquisitionPlanLine.plan_id) if x.plan_id in plans]),
        Section("Beslissingen", "Je deals: gekocht, overgeslagen of in de gaten gehouden.",
                [moment("Datum"), text("Product"), text("Winkel"), text("Beslissing"), text("Reden"), num("Score"),
                 text("Beoordeling"), money("Inkoopprijs", False), money("Verwachte verkoopprijs", False),
                 money("Verwachte winst per stuk", False), money("Marktprijs toen", False),
                 yes_no("Verkoopprijs uit de markt"), num("Aankoop nr.")],
                [[local(d.decided_at), product(d.product_id), shops.get(d.shop_id), word("decision", d.decision),
                  d.reason, d.score, word("score", d.status), d.buy_price_cents, d.expected_resale_cents,
                  d.expected_profit_cents, d.market_median_cents, d.resale_from_market, d.preparation_id]
                 for d in rows(DealRecord, DealRecord.decided_at)]),
        Section("Budget", "Je bestedingslimieten per set, product of winkel. Je totale budget staat bij Instellingen.",
                [text("Soort"), text("Voor"), money("Limiet", False), text("Notities")],
                [[word("scope", b.scope), scope_names[b.scope](b.scope_id), b.limit_cents, b.notes]
                 for b in rows(BudgetAllocation)]),
        Section("Doelen per product", "Je eigen richtprijzen, aantallen en notities per product.",
                [text("Product"), text("Taal"), money("Doelprijs", False), money("Maximumprijs", False),
                 money("Verwachte verkoopprijs", False), num("Gewenst aantal"), num("Maximum aantal"), text("Notities")],
                [[product(x.product_id), language(x.product_id), x.target_price_cents, x.max_price_cents,
                  x.expected_resale_cents, x.desired_quantity, x.max_quantity, x.notes]
                 for x in rows(ProductPlan, ProductPlan.product_id)]),
        Section("Gevolgde producten", "Welke producten je bij welke winkel volgt.",
                [text("Product"), text("Taal"), text("Winkel"), yes_no("Actief"), num("Maximum per bestelling"),
                 text("Link"), text("Notities")],
                [[product(w.product_id), language(w.product_id), shops.get(w.shop_id), w.is_active, w.max_per_order,
                  w.product_url, w.notes] for w in rows(ProductWatchlist, ProductWatchlist.product_id)]),
        Section("Releases", "Je planning voor nieuwe sets.",
                [text("Set"), moment("Volgen vanaf"), yes_no("Automatisch starten"), text("Status"),
                 moment("Gestart op"), num("Melding dagen vooraf"), text("Notities")],
                [[sets.get(r.set_id), local(r.monitoring_start_at), r.auto_activate, word("schedule", r.status),
                  local(r.activated_at), r.notify_days_before, r.notes] for r in rows(ReleaseSchedule)]),
        Section("Whatnot-bestellingen", "Bestellingen die via de Whatnot-koppeling zijn opgehaald.",
                [text("Bestelling"), text("Artikel"), moment("Datum"), text("Titel"), text("Product in de app"),
                 num("Aantal"), Column("Prijs per stuk", "amount"), Column("Geschatte kosten", "amount"),
                 text("Valuta"), text("Status in de app"), text("Status bij Whatnot"), text("Soort"), text("Link"),
                 text("Whatnot-productnr.")],
                [[o.whatnot_order_id, o.whatnot_item_id, local(o.ordered_at), o.title, product(o.product_id),
                  o.quantity, o.unit_price_cents, o.fees_cents, o.currency, word("whatnot", o.state), o.order_status,
                  o.transaction_type, o.order_url, o.whatnot_product_id]
                 for o in rows(WhatnotOrderItem, WhatnotOrderItem.ordered_at)]),
        Section("Whatnot-aanbod", "Je producten op Whatnot, zoals laatst opgehaald.",
                [text("Titel"), text("Variant"), text("SKU"), num("Beschikbaar"), Column("Prijs", "amount"),
                 Column("Kostprijs", "amount"), text("Valuta"), moment("Opgehaald op"), text("Link"),
                 text("Whatnot-productnr."), text("Whatnot-variantnr.")],
                [[x.title, x.variant, x.sku, x.available_quantity, x.price_cents, x.cost_cents, x.currency,
                  local(x.synced_at), x.url, x.whatnot_product_id, x.whatnot_variant_id]
                 for x in rows(WhatnotListing, WhatnotListing.title)]),
        Section("Whatnot-koppelingen", "Welk Whatnot-product bij welk product in de app hoort.",
                [text("Whatnot-product of titel"), text("Product in de app")],
                [[x.key.split(":", 1)[-1], product(x.product_id)] for x in rows(WhatnotLink)]),
        Section("Verkoopplatformen", "De kosten per platform zoals je die hebt ingesteld.",
                [text("Naam"), yes_no("In gebruik"), pct("Commissie"), pct("Betaalkosten"),
                 money("Vast bedrag per bestelling", False), money("Maximale commissie", False), text("Notities")],
                [[p.name, p.enabled, p.commission_pct, p.payment_pct, p.fixed_fee_cents, p.commission_cap_cents, p.notes]
                 for p in rows(SalesPlatform, SalesPlatform.sort_order)]),
        Section("Meldingen", "Meldingen die de app voor je maakte.",
                [moment("Datum"), text("Soort"), text("Titel"), text("Tekst"), text("Product"), text("Winkel"),
                 text("Link"), moment("Verstuurd"), moment("Gelezen")],
                [[local(n.created_at), word("alert", n.category), n.title, n.body, product(n.product_id),
                  shops.get(n.shop_id), n.url, local(n.sent_at), local(n.read_at)]
                 for n in rows(Notification, Notification.created_at)]),
        Section("Feedback", "Berichten die jullie aan ons stuurden, met het antwoord.",
                [moment("Datum"), text("Van"), text("Soort"), text("Bericht"), text("Pagina"), text("Status"),
                 text("Antwoord"), moment("Afgehandeld op")],
                [[local(f.created_at), username(f.user_id), word("feedback", f.kind), f.message, f.page,
                  word("feedback_status", f.status), f.reply, local(f.handled_at)]
                 for f in rows(Feedback, Feedback.created_at)]),
        Section("Team", "Wie een login heeft. Wachtwoorden staan hier nooit in.",
                [text("Gebruikersnaam"), text("E-mail"), yes_no("Eigenaar"), yes_no("Simpele modus"),
                 text("Telegram chat-id"), moment("Gemaakt")],
                [[u.username, u.email, u.is_owner, u.simple_mode, u.telegram_chat_id, local(u.created_at)]
                 for u in users.values()]),
        Section("Akkoord voorwaarden", "Wie wanneer akkoord ging met welke versie van de voorwaarden.",
                [text("Gebruikersnaam"), text("Versie"), moment("Akkoord op"), yes_no("Zakelijk gebruik"),
                 text("Vingerafdruk van de tekst")],
                [[username(t.user_id), t.version, local(t.accepted_at), t.business_use, t.text_sha256]
                 for t in rows(TermsAcceptance, TermsAcceptance.accepted_at)]),
        Section("Instellingen", "Je account en je instellingen.", [text("Onderdeel"), Column("Waarde", "value")],
                _settings(workspace, settings, connections, local, username)),
    ]
    dates = [local(x) for x in (*(lot.ordered_at for lot in lots), *(s.sold_at for s in sales))]
    return Administration(
        business=workspace.name, made_at=local(datetime.now(timezone.utc)),
        first_date=min(dates).date() if dates else None, last_date=max(dates).date() if dates else None, total=total,
        stock_units=sum(r[2] for r in stock_rows), stock_cost=sum(r[4] for r in stock_rows),
        stock_value=sum(values) if values else None, stock_units_without_value=no_value,
        demo_left_out=demo_left_out, sections=sections)


def _flat(value) -> str | None:
    """Stored check results and plan summaries as readable text: 'name: value' parts."""
    if value in (None, "", [], {}):
        return None
    if isinstance(value, dict):
        return "; ".join(f"{k}: {_flat(v)}" for k, v in value.items() if v not in (None, "", [], {}))
    if isinstance(value, list):
        return " | ".join(_flat(v) or "" for v in value)
    if isinstance(value, bool):
        return "ja" if value else "nee"
    return str(value)


@dataclass(frozen=True)
class Euro:
    """An amount in a column with mixed values (the settings list)."""
    cents: int


@dataclass(frozen=True)
class Percent:
    value: float


def _settings(ws: Workspace, s, connections, local, username) -> list[list]:
    def euro(cents):
        return None if cents is None else Euro(cents)

    out = [
        ["Bedrijf", ws.name], ["Account gemaakt op", local(ws.created_at)],
        ["Abonnement", word("account_plan", ws.plan)],
        ["Volgend abonnement", word("account_plan", ws.next_plan) if ws.next_plan else None], ["Status van het account", word("account_status", ws.status)],
        ["Proefperiode tot", local(ws.trial_ends_at)], ["Betaald tot", local(ws.paid_until)],
        ["Founder", ws.founder], ["Korting op het abonnement", Percent(ws.discount_pct)],
        ["Valuta van het abonnement", ws.currency],
        ["Betaling per", "jaar" if ws.billing_interval == "year" else "maand"],
        ["Klantnummer bij Mollie", ws.billing_customer_id], ["Abonnementsnummer bij Mollie", ws.billing_subscription_id],
        ["AI-vragen gesteld in " + ws.ai_month if ws.ai_month else "AI-vragen gesteld", ws.ai_questions_used],
        ["Land", s.country], ["Valuta", s.currency], ["Tijdzone", s.timezone], ["Thema", s.theme],
        ["Platformkosten (standaard)", Percent(s.marketplace_fee_pct)],
        ["Betaalkosten (standaard)", Percent(s.payment_fee_pct)],
        ["Vaste betaalkosten", euro(s.payment_fee_fixed_cents)], ["Verzendkosten per verkoop", euro(s.outbound_shipping_cents)],
        ["Verpakking per verkoop", euro(s.packaging_cents)], ["Overige kosten per verkoop", euro(s.other_costs_cents)],
        ["Belasting in de winstberekening", Percent(s.tax_pct)], ["Minimale winst", euro(s.min_profit_cents)],
        ["Minimale marge", Percent(s.min_margin_pct)], ["Minimaal rendement", Percent(s.min_roi_pct)],
        ["Totaal budget", euro(s.total_budget_cents)], ["Maximum per aankoop", euro(s.max_purchase_cents)],
        ["Whatnot-commissie", Percent(s.whatnot_commission_pct)],
        ["Whatnot-betaalkosten", Percent(s.whatnot_processing_pct)],
        ["Whatnot vast bedrag per bestelling", euro(s.whatnot_processing_fixed_cents)],
        ["Release-modus aan tot", local(s.release_boost_until)], ["Telegram-meldingen", s.telegram_enabled],
        ["Telegram chat-id", s.telegram_chat_id],
        ["Telegram-soorten", ", ".join(word("alert", c) for c in s.telegram_categories)
         if s.telegram_categories is not None else "Alle"],
        ["Telegram laatst verstuurd", local(s.telegram_last_sent_at)],
    ]
    for c in connections:
        out += [["Whatnot gekoppeld op", local(c.created_at)], ["Whatnot gekoppeld door", username(c.connected_by_user_id)],
                ["Whatnot laatst opgehaald", local(c.last_sync_at)]]
    return out
