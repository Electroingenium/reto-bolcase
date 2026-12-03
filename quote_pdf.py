from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INK = colors.HexColor("#28211d")
MUTED = colors.HexColor("#6e6159")
ACCENT = colors.HexColor("#a94226")
LINE = colors.HexColor("#e9ded5")
PALE = colors.HexColor("#f9f1eb")
LOGO = Path(__file__).resolve().parent / "assets" / "bolcase-logo.png"


def _number(value, spec, suffix):
    if value is None:
        return "Sin datos"
    return format(value, spec).replace(",", "_").replace(".", ",").replace("_", ".") + suffix


def _page(canvas, doc):
    width, height = A4
    canvas.setFillColor(INK)
    canvas.rect(0, height - 72, width, 72, fill=1, stroke=0)
    canvas.drawImage(str(LOGO), doc.leftMargin, height - 60, width=48, height=48, mask="auto")
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 18)
    canvas.drawString(doc.leftMargin + 60, height - 43, "BOLCASE")
    canvas.setFont("Helvetica", 9)
    canvas.drawRightString(width - doc.rightMargin, height - 39, "NEUMÁTICOS INDUSTRIALES")
    canvas.setStrokeColor(LINE)
    canvas.line(doc.leftMargin, 44, width - doc.rightMargin, 44)
    canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 28, "Comercial Bolcase")
    canvas.drawRightString(width - doc.rightMargin, 28, str(doc.page))


def render_quote_pdf(quote):
    output = BytesIO()
    doc = SimpleDocTemplate(
        output, pagesize=A4, leftMargin=46, rightMargin=46, topMargin=96, bottomMargin=59,
        title=f"Cotización {quote['id']} | Bolcase", author="Comercial Bolcase",
    )
    heading = ParagraphStyle("heading", fontName="Helvetica-Bold", fontSize=23, leading=27, textColor=INK)
    section = ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=13, leading=17, spaceAfter=8, textColor=INK)
    stage = ParagraphStyle("stage", fontName="Helvetica-Bold", fontSize=10.5, leading=14,
                           spaceBefore=5, spaceAfter=3, textColor=INK, keepWithNext=True)
    body = ParagraphStyle("body", fontSize=10, leading=14, spaceAfter=3, textColor=MUTED)
    note = ParagraphStyle("note", parent=body, leftIndent=12)
    caption = ParagraphStyle("caption", parent=body, fontName="Helvetica-Bold", fontSize=9)
    value = ParagraphStyle("value", fontName="Helvetica-Bold", fontSize=16, leading=21, textColor=ACCENT)
    result = quote["result"]
    facts = (
        ("PVP recomendado", _number(result.get("SEGUNDA_ESTIMACION"), ",.2f", " €")),
        ("Margen bruto", _number(result.get("MARGEN_EUR"), ",.2f", " €")),
        ("Aceptación estimada", _number(result.get("PROB_ACEPTACION"), ".1%", "")),
    )
    cells = [[Paragraph(label, caption), Paragraph(amount, value)] for label, amount in facts]
    summary = Table(
        [cells],
        colWidths=[(doc.width - 12) / len(facts)] * len(facts),
        style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), PALE),
            ("INNERGRID", (0, 0), (-1, -1), .5, LINE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 11),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
        ]),
    )
    cost = _number(quote["pcompra"], ",.2f", " €")
    story = [
        Paragraph(f"Cotización {quote['id']}", heading),
        Spacer(1, 6),
        Paragraph(quote["fecha"].strftime("%d/%m/%Y"), body),
        Paragraph(f"{escape(quote['medida'])} · {escape(quote['marca'])}", section),
        Paragraph(f"<b>Cliente</b> {escape(quote['cliente'])} · <b>Coste del proveedor</b> {cost}", body),
        Spacer(1, 10),
        summary,
        Spacer(1, 18),
        Paragraph("Informe del modelo", section),
    ]
    for line in result["informe"].splitlines()[1:]:
        content = line.strip()
        if content:
            is_stage = content[:2] in ("1)", "2)", "3)", "4)")
            story.append(Paragraph(escape(content), stage if is_stage else note))
    doc.build(story, onFirstPage=_page, onLaterPages=_page)
    return output.getvalue()
