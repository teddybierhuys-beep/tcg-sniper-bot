"""The administration as an Excel workbook: an overview tab, then one tab per kind of record.

Totals are written as numbers, not formulas: phones, previews and Excel's protected view show
formulas without a stored result as empty or 0.
"""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.services.administration.collect import Administration, Column, Euro, Percent, Section

EURO = '"€" #,##0.00;[Red]-"€" #,##0.00'
FORMATS = {"money": EURO, "amount": "#,##0.00", "date": "dd-mm-yyyy", "datetime": "dd-mm-yyyy hh:mm", "pct": '0.0#"%"',
           "int": "0"}
WIDTHS = {"money": 15, "amount": 13, "date": 12, "datetime": 17, "pct": 13, "int": 12, "bool": 13, "value": 34}
MAX_TEXT = 32_767   # Excel's limit for one cell

BLUE = "1D4ED8"


def _font(**style) -> Font:
    return Font(**{"name": "Calibri", "size": 11, **style})


HEAD = PatternFill("solid", fgColor=BLUE)
TOTAL_LINE = Border(top=Side(style="thin", color="71717A"))
TOP, WRAP = Alignment(vertical="top"), Alignment(vertical="top", wrap_text=True, horizontal="left", indent=1)
NUMBERS = ("money", "amount", "int", "pct")


def _clean(text: str) -> str:
    return ILLEGAL_CHARACTERS_RE.sub("", text)[:MAX_TEXT]


def _cell(ws, value, kind: str = "text", *, bold: bool = False) -> WriteOnlyCell:
    fmt = FORMATS.get(kind)
    if isinstance(value, Euro):
        value, fmt = value.cents / 100, EURO
    elif isinstance(value, Percent):
        value, fmt = float(value.value), FORMATS["pct"]
    elif isinstance(value, bool):
        value, fmt = "Ja" if value else "Nee", None
    elif value is not None and kind in ("money", "amount"):
        value = value / 100
    elif value is not None and kind == "pct":
        value = float(value)
    elif kind == "value" and hasattr(value, "strftime"):
        fmt = FORMATS["datetime"]
    if isinstance(value, str):
        value = _clean(value)
    c = WriteOnlyCell(ws, value=value)
    if isinstance(value, str):
        c.data_type = "s"   # text from others ("=HYPERLINK(...)") must never run as a formula
        c.alignment = WRAP
    else:
        c.alignment = Alignment(vertical="top", horizontal="left") if kind == "value" else TOP
        if fmt:
            c.number_format = fmt
    c.font = _font(bold=bold)
    return c


def _width(col: Column, rows: list[list], i: int) -> int:
    if col.kind != "text":
        return max(WIDTHS[col.kind], min(len(col.title) + 3, 20))
    longest = max((len(str(r[i])) for r in rows[:500] if r[i] is not None), default=0)
    return min(max(longest, len(col.title)) + 3, 45)


def _table(wb: Workbook, s: Section) -> None:
    ws = wb.create_sheet(s.title)
    for i, col in enumerate(s.columns):
        ws.column_dimensions[get_column_letter(i + 1)].width = _width(col, s.rows, i)
    ws.freeze_panes = "A2"
    ws.sheet_view.zoomScale = 100
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9   # A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    last = get_column_letter(len(s.columns))
    ws.auto_filter.ref = f"A1:{last}{len(s.rows) + 1}"
    head = []
    for col in s.columns:
        c = WriteOnlyCell(ws, value=col.title)
        c.font, c.fill = _font(bold=True, color="FFFFFF"), HEAD
        c.alignment = Alignment(vertical="center", wrap_text=True, horizontal="right") if col.kind in NUMBERS \
            else Alignment(vertical="center", wrap_text=True, horizontal="left", indent=1)
        head.append(c)
    ws.append(head)
    for row in s.rows:
        ws.append([_cell(ws, v, col.kind) for v, col in zip(row, s.columns, strict=True)])
    if s.rows and any(c.total for c in s.columns):
        ws.append([])   # keeps the total out of the filter and sorting
        cells = [_cell(ws, "Totaal" if i == 0 else sum(r[i] or 0 for r in s.rows) if c.total else None,
                       "text" if i == 0 else c.kind, bold=True) for i, c in enumerate(s.columns)]
        for c in cells:
            c.border = TOTAL_LINE
        ws.append(cells)


def _line(ws, text: str) -> WriteOnlyCell:
    """Text that may run on over the empty cells next to it."""
    c = _cell(ws, text)
    c.alignment = Alignment(vertical="top", horizontal="left", indent=1)
    return c


def _overview(wb: Workbook, a: Administration, filled: list[Section], empty: list[Section]) -> None:
    ws = wb.create_sheet("Overzicht")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 40, 28, 75
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    def heading(text: str) -> None:
        ws.append([])
        c = WriteOnlyCell(ws, value=text)
        c.font = _font(bold=True, size=13, color=BLUE)
        c.alignment = Alignment(horizontal="left", indent=1)
        ws.append([c])

    title = _cell(ws, f"Administratie van {a.business}")
    title.font, title.alignment = _font(bold=True, size=18), Alignment(horizontal="left", indent=1)
    ws.append([title])
    ws.append([_line(ws, f"Gemaakt met LootTracker op {a.made_at:%d-%m-%Y} om {a.made_at:%H:%M}")])

    heading("In het kort")
    if a.first_date:
        ws.append([_cell(ws, "Periode"), _line(ws, f"{a.first_date:%d-%m-%Y} t/m {a.last_date:%d-%m-%Y}")])
    t = a.total
    for label, value, kind in (
            ("Uitgegeven aan inkoop", t.spent, "money"), ("Omzet", t.revenue, "money"),
            ("Verkoopkosten", t.selling_costs, "money"),
            ("Inkoopwaarde van verkochte producten", t.cost_basis, "money"),
            ("Winst op verkopen", t.profit, "money"), ("Stuks ingekocht", t.units_bought, "int"),
            ("Stuks verkocht", t.units_sold, "int"), ("Stuks op voorraad", a.stock_units, "int"),
            ("Kostprijs van je voorraad", a.stock_cost, "money"),
            ("Geschatte waarde van je voorraad", a.stock_value, "money")):
        c = _cell(ws, "Onbekend" if value is None else value, "text" if value is None else kind,
                  bold=label == "Winst op verkopen")
        c.alignment = Alignment(horizontal="left", indent=1)
        note = f"Van {a.stock_units_without_value} stuks is de waarde onbekend; die tellen niet mee." \
            if label.startswith("Geschatte") and a.stock_value is not None and a.stock_units_without_value else None
        ws.append([_cell(ws, label, bold=label == "Winst op verkopen"), c, _cell(ws, note)])

    heading("Wat staat waar")
    for s in filled:
        link = _cell(ws, s.title)
        link.hyperlink = f"#'{s.title}'!A1"
        link.font = _font(color=BLUE, underline="single")
        n = len(s.rows)
        ws.append([link, _line(ws, f"{n} {'regel' if n == 1 else 'regels'}"), _cell(ws, s.about)])
    if empty:
        ws.append([_cell(ws, "Nog niets ingevuld"), None, _cell(ws, ", ".join(s.title for s in empty))])

    heading("Goed om te weten")
    for subject, explanation in a.notes:
        ws.append([_cell(ws, subject), None, _cell(ws, explanation)])


def build(a: Administration) -> bytes:
    wb = Workbook(write_only=True)
    wb.properties.title, wb.properties.creator = _clean(f"Administratie {a.business}")[:200], "LootTracker"
    filled = [s for s in a.sections if s.rows]
    _overview(wb, a, filled, [s for s in a.sections if not s.rows])
    for s in filled:
        _table(wb, s)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
