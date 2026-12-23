"""Turns form validation errors into a Dutch sentence that names the field."""
FIELDS = {
    "name": "Naam", "username": "Gebruikersnaam", "password": "Wachtwoord", "new_password": "Nieuw wachtwoord",
    "current_password": "Huidig wachtwoord", "email": "E-mailadres", "business_name": "Bedrijfsnaam",
    "quantity": "Aantal", "max_quantity": "Maximum aantal", "desired_quantity": "Gewenst aantal", "max_per_order": "Maximum per klant",
    "price_cents": "Prijs", "unit_price_cents": "Prijs per stuk", "sale_price_cents": "Verkoopprijs", "shipping_cents": "Verzendkosten",
    "target_price_cents": "Doelprijs", "max_price_cents": "Maximumprijs", "expected_resale_cents": "Verwachte verkoopprijs",
    "expected_price_cents": "Verwachte prijs", "fees_cents": "Platformkosten", "limit_cents": "Limiet", "total_budget_cents": "Totaalbudget",
    "max_purchase_cents": "Maximum per aankoop", "url": "Link", "product_url": "Link", "website": "Website", "image_url": "Link naar de foto",
    "source_url": "Bron", "product_id": "Product", "shop_id": "Winkel", "set_id": "Set", "category_id": "Type", "scope_id": "Keuze",
    "code": "Code", "language": "Taal", "country": "Land", "priority": "Prioriteit", "notes": "Notities", "reason": "Reden",
    "location": "Plek", "reference": "Bestelnummer", "order_reference": "Bestelnummer", "question": "Vraag", "message": "Bericht",
    "release_date": "Releasedatum", "observed_at": "Datum", "sold_at": "Verkoopdatum", "ordered_at": "Besteldatum",
    "scan_interval_minutes": "Aantal minuten", "telegram_chat_id": "Chat-id", "value": "Nummer", "commission_pct": "Commissie",
    "payment_pct": "Betaalkosten",
}


def _number(v) -> str:
    return f"{v:g}".replace(".", ",") if isinstance(v, (int, float)) else str(v)


def _text(error: dict, field: str) -> str:
    kind, ctx = error.get("type", ""), error.get("ctx") or {}
    money = field.endswith("_cents")
    if kind == "missing" or (kind.endswith("_type") and error.get("input") is None):
        return "is nog leeg"
    if kind == "string_too_short":
        return "is nog leeg" if ctx.get("min_length") == 1 else f"moet minstens {ctx.get('min_length')} tekens hebben"
    if kind == "string_too_long":
        return f"mag maximaal {ctx.get('max_length')} tekens hebben"
    if kind in ("greater_than_equal", "greater_than"):
        low = ctx.get("ge", ctx.get("gt", 0))
        if money:
            return "mag niet lager zijn dan nul" if low <= 0 else f"moet minstens {_number(low / 100)} euro zijn"
        return f"moet {'minstens' if kind == 'greater_than_equal' else 'meer dan'} {_number(low)} zijn"
    if kind in ("less_than_equal", "less_than"):
        high = ctx.get("le", ctx.get("lt", 0))
        return "is te hoog" if money else f"mag niet hoger zijn dan {_number(high)}"
    if kind.startswith("int") or kind.startswith("float") or kind.startswith("decimal"):
        return "moet een getal zijn"
    if kind.startswith("date"):
        return "is geen geldige datum"
    if kind.startswith("url"):
        return "is geen geldige link"
    if kind == "string_pattern_mismatch":
        return "heeft tekens die niet mogen"
    return "klopt niet"


def explain(errors) -> str:
    lines = []
    for e in errors[:3]:
        if e.get("type") == "value_error":   # our own rules already say it in plain Dutch
            line = str((e.get("ctx") or {}).get("error") or e.get("msg", "")).removeprefix("Value error, ")
        elif e.get("type") == "json_invalid":
            line = "Het verzoek kon niet worden gelezen."
        else:
            field = next((str(x) for x in reversed(e.get("loc", ())) if isinstance(x, str) and x not in ("body", "query", "path")), "")
            line = f"{FIELDS.get(field, 'Een van de velden')} {_text(e, field)}."
        if line not in lines:
            lines.append(line)
    return " ".join(lines) or "Een van de velden klopt niet."
