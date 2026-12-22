"""The administration as a Word report: the figures and lists a person wants to read or print.
The complete records are in the Excel file (excel.py)."""
import re
from io import BytesIO

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from app.services.administration.collect import Administration, Column, Section

MAX_ROWS = 300   # longer lists are cut to the newest rows; the report says so
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
# Characters that are not allowed in a Word file (they can appear in titles from other platforms).
BAD_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def euro(cents: int | None) -> str:
    if cents is None:
        return "Onbekend"
    s = f"{abs(cents) / 100:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return f"{'-' if cents < 0 else ''}€ {s}"


def _text(value, kind: str) -> str:
    if value is None:
        return "-"
    if kind == "money":
        return euro(value)
    if kind == "date":
        return f"{value:%d-%m-%Y}"
    return BAD_CHARS.sub("", str(value))


def _shade(cell, color: str) -> None:
    shd = OxmlElement("w:shd")
    for k, v in (("val", "clear"), ("color", "auto"), ("fill", color)):
        shd.set(qn(f"w:{k}"), v)
    cell._tc.get_or_add_tcPr().append(shd)


def _write(cell, text: str, *, right: bool = False, bold: bool = False, white: bool = False) -> None:
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    if right:
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run(text)
    run.font.size, run.bold = Pt(8.5), bold
    if white:
        run.font.color.rgb = RGBColor(255, 255, 255)


def _table(doc, columns: list[Column], rows: list[list], widths: list[float], total: list | None = None) -> None:
    t = doc.add_table(rows=1, cols=len(columns), style="Table Grid")
    t.alignment, t.autofit = WD_TABLE_ALIGNMENT.CENTER, False
    for col, w in zip(t.columns, widths, strict=True):
        col.width = Cm(w)
    right = [c.kind in ("money", "int") for c in columns]

    def fill(row, values, **style) -> None:
        for i, (cell, v) in enumerate(zip(row.cells, values, strict=True)):
            cell.width = Cm(widths[i])
            _write(cell, v, right=right[i], **style)
        cant_split = OxmlElement("w:cantSplit")
        row._tr.get_or_add_trPr().append(cant_split)

    fill(t.rows[0], [c.title for c in columns], bold=True, white=True)
    for cell in t.rows[0].cells:
        _shade(cell, "1D4ED8")
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))   # repeat on every page
    for r in rows:
        fill(t.add_row(), [_text(v, c.kind) for v, c in zip(r, columns, strict=True)])
    if total:
        row = t.add_row()
        fill(row, ["" if v is None else _text(v, c.kind) for v, c in zip(total, columns, strict=True)], bold=True)
        for cell in row.cells:
            _shade(cell, "E4E4E7")
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def _pick(s: Section, picks: list[tuple[str, str, float]]) -> tuple[list[Column], list[list], list[float], list | None]:
    """A few columns of a section: (column title, shorter title for the report, width in cm)."""
    titles = [c.title for c in s.columns]
    idx = [titles.index(name) for name, _, _ in picks]
    cols = [Column(short, s.columns[i].kind, s.columns[i].total) for i, (_, short, _) in zip(idx, picks)]
    rows = [[r[i] for i in idx] for r in s.rows]
    total = [sum(r[n] or 0 for r in rows) if c.total else None for n, c in enumerate(cols)] \
        if any(c.total for c in cols) else None
    if total:
        cols[0].kind, total[0] = "text", "Totaal"
        rows = [[f"{r[0]:%d-%m-%Y}" if hasattr(r[0], "strftime") else r[0], *r[1:]] for r in rows]
    return cols, rows, [w for _, _, w in picks], total


def _footer(section, business: str) -> None:
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(f"Administratie van {_text(business, 'text')} - pagina ").font.size = Pt(8)
    run = p.add_run()
    run.font.size = Pt(8)
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        el = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            el.set(qn("w:fldCharType"), kind)
        else:
            el.text = text
        run._r.append(el)


PERIOD = [("Ingekocht (stuks)", "Ingekocht", 2), ("Uitgegeven aan inkoop", "Uitgegeven", 2.6),
          ("Verkocht (stuks)", "Verkocht", 1.9), ("Omzet", "Omzet", 2.6), ("Verkoopkosten", "Verkoopkosten", 2.6),
          ("Winst op verkopen", "Winst", 2.6)]


def build(a: Administration) -> bytes:
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = Cm(1.8)
    page.top_margin = page.bottom_margin = Cm(1.8)
    doc.styles["Normal"].font.name, doc.styles["Normal"].font.size = "Calibri", Pt(10.5)
    doc.styles["Normal"].element.find(qn("w:rPr")).append(_dutch())
    for name in ("Title", "Heading 1"):
        style = doc.styles[name]
        style.font.name, style.font.color.rgb = "Calibri", BLUE
        fonts = style.element.rPr.rFonts   # the theme font would win over the name otherwise
        for key in [k for k in fonts.attrib if "Theme" in k]:
            del fonts.attrib[key]
    doc.core_properties.title, doc.core_properties.author = _text(f"Administratie {a.business}", "text")[:200], "LootTracker"
    doc.core_properties.comments = ""
    _footer(page, a.business)

    doc.add_heading(_text(f"Administratie van {a.business}", "text"), 0)
    period = f" Periode: {a.first_date:%d-%m-%Y} t/m {a.last_date:%d-%m-%Y}." if a.first_date else ""
    doc.add_paragraph(f"Gemaakt met LootTracker op {a.made_at:%d-%m-%Y} om {a.made_at:%H:%M}.{period}")
    doc.add_paragraph("Dit is het overzicht om te lezen en te printen. Alle gegevens, tot in detail, staan in het "
                      "Excel-bestand dat bij je administratie hoort.")

    doc.add_heading("In het kort", 1)
    t = a.total
    value = euro(a.stock_value)
    if a.stock_value is not None and a.stock_units_without_value:
        value += f" (zonder {a.stock_units_without_value} stuks met onbekende waarde)"
    _table(doc, [Column("Onderdeel"), Column("Totaal")], [
        ["Uitgegeven aan inkoop", f"{euro(t.spent)} ({t.units_bought} stuks)"],
        ["Omzet", f"{euro(t.revenue)} ({t.units_sold} stuks)"],
        ["Verkoopkosten", euro(t.selling_costs)],
        ["Inkoopwaarde van verkochte producten", euro(t.cost_basis)],
        ["Winst op verkopen", euro(t.profit)],
        ["Voorraad, kostprijs", f"{euro(a.stock_cost)} ({a.stock_units} stuks)"],
        ["Voorraad, geschatte waarde", value],
    ], [7, 9.5])

    def part(title: str, name: str, picks: list[tuple[str, str, float]], *, newest_first: bool = False) -> None:
        s = a.section(name)
        if not s.rows:
            return
        doc.add_heading(title, 1)
        cols, rows, widths, total = _pick(s, picks)
        if newest_first:
            rows = rows[::-1]
        if len(rows) > MAX_ROWS:
            which = "nieuwste" if newest_first else "eerste"
            doc.add_paragraph(f"Hier staan de {which} {MAX_ROWS} van {len(rows)} regels. De volledige lijst staat in het "
                              f"Excel-bestand, tabblad {name}. Het totaal onderaan telt alle regels mee.")
        _table(doc, cols, rows[:MAX_ROWS], widths, total)

    part("Per jaar", "Per jaar", [("Jaar", "Jaar", 2.6), *PERIOD])
    part("Per maand", "Per maand", [("Maand", "Maand", 2.6), *PERIOD], newest_first=True)
    part("Per verkoopplatform", "Per platform", [("Platform", "Platform", 5), *PERIOD[2:]])
    part("Voorraad", "Voorraad", [
        ("Product", "Product", 6.2), ("Taal", "Taal", 1.2), ("Aantal over", "Aantal", 1.5),
        ("Kostprijs totaal", "Kostprijs", 2.5), ("Geschatte waarde totaal", "Geschatte waarde", 2.7),
        ("Bewaarplek", "Bewaarplek", 3)])
    part("Inkopen", "Inkopen", [
        ("Datum", "Datum", 2.2), ("Product", "Product", 6.6), ("Winkel", "Winkel", 3.1), ("Aantal", "Aantal", 1.5),
        ("Totaal betaald", "Totaal", 2.5), ("Bestelnummer", "Bestelnr.", 1.9)], newest_first=True)
    part("Verkopen", "Verkopen", [
        ("Datum", "Datum", 2.2), ("Product", "Product", 5.8), ("Platform", "Platform", 2.3), ("Aantal", "Aantal", 1.5),
        ("Omzet", "Omzet", 2.4), ("Winst", "Winst", 2.4)], newest_first=True)
    part("Leveranciers", "Leveranciers", [
        ("Naam", "Naam", 4.5), ("Status", "Status", 2.4), ("E-mail", "E-mail", 5), ("Telefoon", "Telefoon", 2.8),
        ("Land", "Land", 1.6)])

    doc.add_heading("Goed om te weten", 1)
    for subject, explanation in a.notes:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(f"{subject}: ").bold = True
        p.add_run(explanation)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def _dutch():
    """Spelling check in Dutch instead of English."""
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "nl-NL")
    return lang
