"""Downloading the whole administration as Excel and Word."""
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from docx import Document
from openpyxl import load_workbook

from app.core.config import get_settings
from app.database.base import Base
from app.database.session import SessionLocal
from app.database.tenancy import scoped, set_workspace
from app.models import (
    Notification, Product, PurchaseHistory, SaleRecord, TenantScoped, User, WhatnotConnection, WhatnotItemState,
    WhatnotOrderItem, Workspace,
)
from app.services import billing
from app.services.administration import excel, word
from app.services.administration.collect import COVERED, collect
from tests.test_workspaces import _product, _signup, owner, signup_on, two_shops  # noqa: F401 (fixtures)

XLSX, DOCX = "/api/account/export/xlsx", "/api/account/export/docx"


def _book(client):
    r = client.get(XLSX)
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"].startswith('attachment; filename="administratie-')
    return load_workbook(BytesIO(r.content))


def _records(ws) -> list[dict]:
    rows = list(ws.iter_rows(values_only=True))
    return [dict(zip(rows[0], r)) for r in rows[1:]]


def _doc_text(client) -> str:
    r = client.get(DOCX)
    assert r.status_code == 200, r.text
    d = Document(BytesIO(r.content))
    return "\n".join([p.text for p in d.paragraphs] + [c.text for t in d.tables for row in t.rows for c in row.cells])


@pytest.fixture
def shop_a(two_shops, db):  # noqa: F811
    """Business A bought 3 for 40.00 each plus 6.00 shipping (42.00 a piece) and sold 2 for 60.00."""
    a, b = two_shops
    pid = _product(db)
    lot = a.post("/api/inventory/lots", json={"product_id": pid, "quantity": 3, "unit_price_cents": 4000,
                                              "shipping_cents": 600, "ordered_at": "2026-10-05T10:00:00Z"}).json()
    r = a.post(f"/api/inventory/lots/{lot['id']}/sales", json={
        "quantity": 2, "sale_price_cents": 6000, "platform": "whatnot", "fees_cents": 1200,
        "sold_at": "2026-11-30T23:30:00Z"})   # already 1 December in the Netherlands
    assert r.status_code == 201, r.text
    return a, b


def test_every_table_with_business_data_is_in_the_file():
    tables = {m.class_.__tablename__ for m in Base.registry.mappers if issubclass(m.class_, TenantScoped)}
    assert tables == COVERED, "Add the new table to app/services/administration/collect.py"


def test_excel_has_purchases_sales_stock_and_totals(shop_a):
    wb = _book(shop_a[0])
    sale = _records(wb["Verkopen"])[0]
    assert (sale["Product"], sale["Platform"], sale["Aantal"]) == ("Shared ETB", "Whatnot", 2)
    assert (sale["Omzet"], sale["Platformkosten"], sale["Inkoopwaarde"], sale["Winst"]) == (120, 12, 84, 24)
    buy = _records(wb["Inkopen"])
    assert buy[0]["Totaal betaald"] == 126 and buy[0]["Datum"].date().isoformat() == "2026-10-05"
    assert buy[-1]["Inkoopnr."] == "Totaal" and buy[-1]["Totaal betaald"] == 126
    stock = _records(wb["Voorraad"])[0]
    assert stock["Aantal over"] == 1 and stock["Kostprijs totaal"] == 42
    months = {r["Maand"]: r for r in _records(wb["Per maand"]) if r["Maand"]}
    assert months["2026-10"]["Uitgegeven aan inkoop"] == 126 and months["2026-12"]["Winst op verkopen"] == 24
    assert "2026-11" not in months   # counted in the business's own time zone
    overview = {r[0].value: r[1].value for r in wb["Overzicht"].iter_rows(max_col=2)}
    assert overview["Winst op verkopen"] == 24 and overview["Stuks op voorraad"] == 1


def test_word_has_the_same_figures(shop_a):
    text = _doc_text(shop_a[0])
    assert "Administratie van Kaarten A" in text and "Shared ETB" in text
    assert "€ 120,00 (2 stuks)" in text and "€ 24,00" in text and "€ 126,00" in text


def test_other_businesses_and_team_members_get_nothing(shop_a):
    a, b = shop_a
    wb = _book(b)
    assert "Verkopen" not in wb.sheetnames and "Inkopen" not in wb.sheetnames
    team = [r["Gebruikersnaam"] for r in _records(wb["Team"])]
    assert team == ["b@example.com"]
    assert "Shared ETB" not in _doc_text(b)
    with SessionLocal() as s:   # only the owner of the account may download
        s.query(User).filter_by(email="a@example.com").update({"is_owner": False})
        s.commit()
    assert a.get(XLSX).status_code == a.get(DOCX).status_code == 403


def test_download_needs_login_and_a_known_type(client, shop_a):
    from fastapi.testclient import TestClient
    from app.main import app
    assert TestClient(app).get(XLSX).status_code == 401
    assert shop_a[0].get("/api/account/export/pdf").status_code == 422
    assert "tables" in shop_a[0].get("/api/account/export").json()   # the JSON file still exists


def test_download_still_works_after_cancelling_and_when_access_ended(shop_a, monkeypatch):
    a, _ = shop_a
    monkeypatch.setattr(get_settings(), "mollie_api_key", "test_x")
    monkeypatch.setattr(billing, "_call", lambda *x, **k: {})
    assert a.post("/api/billing/cancel").status_code == 200
    with SessionLocal() as s:
        s.query(Workspace).filter_by(name="Kaarten A").update(
            {"trial_ends_at": datetime.now(timezone.utc) - timedelta(days=1)})
        s.commit()
    assert a.get("/api/inventory").status_code == 402
    assert a.get(XLSX).status_code == a.get(DOCX).status_code == 200


def test_text_from_others_is_never_a_formula_and_secrets_stay_out(shop_a, db):
    a, _ = shop_a
    with scoped(db, None):
        ws = db.query(Workspace).filter_by(name="Kaarten A").one()
        db.add(WhatnotConnection(workspace_id=ws.id, token_encrypted="SECRET-TOKEN", token_hint="oken"))
        db.add(WhatnotOrderItem(workspace_id=ws.id, whatnot_item_id="1", whatnot_order_id="9", order_status="completed",
                                title='=HYPERLINK("https://evil.example","x")\x07', quantity=1, unit_price_cents=100,
                                currency="USD", state=WhatnotItemState.other_currency))
        db.query(PurchaseHistory).update({"location": "=1+1\x0b"})
        db.commit()
    r = a.get(XLSX)
    wb = load_workbook(BytesIO(r.content))
    title = wb["Whatnot-bestellingen"]["D2"]
    assert title.data_type == "s" and title.value.startswith("=HYPERLINK")
    everything = str([[c.value for c in row] for s in wb for row in s.iter_rows()])
    assert "SECRET-TOKEN" not in everything and "$2b$" not in everything
    assert "=1+1" in _doc_text(a)


def test_demo_rows_are_left_out(db):
    p = Product(name="Echt", language="NL")
    db.add(p)
    db.flush()
    for demo in (False, True):
        lot = PurchaseHistory(product_id=p.id, quantity=1, unit_price_cents=1000, total_cents=1000, is_demo=demo)
        db.add(lot)
        db.flush()
        db.add(SaleRecord(lot_id=lot.id, quantity=1, sale_price_cents=1500, platform="ebay", is_demo=demo))
    db.commit()
    a = collect(db, db.get(Workspace, 1))
    assert a.total.units_bought == a.total.units_sold == 1 and a.total.profit == 500
    assert a.demo_left_out == 2 and any("voorbeeldregels" in text for _, text in a.notes)


def test_empty_account_and_strange_name_still_give_files(db):
    ws = db.get(Workspace, 1)
    ws.name = "=Ünï / \"Kaarten\"\r\n\x01 & Co"
    db.commit()
    a = collect(db, ws)
    assert load_workbook(BytesIO(excel.build(a))).sheetnames[0] == "Overzicht"
    assert Document(BytesIO(word.build(a))).paragraphs


def test_long_lists_are_cut_in_word_but_not_in_excel(db):
    p = Product(name="Booster", language="EN")
    db.add(p)
    db.flush()
    start = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    db.add_all([PurchaseHistory(product_id=p.id, quantity=1, unit_price_cents=100, total_cents=100,
                                order_reference=f"ref{i}", ordered_at=start + timedelta(hours=i)) for i in range(305)])
    db.commit()
    a = collect(db, db.get(Workspace, 1))
    ws = load_workbook(BytesIO(excel.build(a)))["Inkopen"]
    assert ws.max_row == 1 + 305 + 2   # header, rows, blank line and total
    d = Document(BytesIO(word.build(a)))
    assert any("nieuwste 300 van 305 regels" in x.text for x in d.paragraphs)
    table = next(t for t in d.tables if t.rows[0].cells[0].text == "Datum")
    assert len(table.rows) == 302 and table.rows[1].cells[5].text == "ref304"
    assert table.rows[-1].cells[4].text == "€ 305,00"


def test_notifications_from_another_business_are_not_mixed_in(shop_a, db):
    with scoped(db, None):
        b = db.query(Workspace).filter_by(name="Kaarten B").one()
        db.add(Notification(workspace_id=b.id, category="restock", title="Alleen voor B", dedupe_key="x"))
        db.commit()
    set_workspace(db, 1)
    assert "Meldingen" not in _book(shop_a[0]).sheetnames
    assert _records(_book(shop_a[1])["Meldingen"])[0]["Titel"] == "Alleen voor B"
