"""Create downloadable inventory reports without opening the browser print dialog."""

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle


def build_report_pdf(title, headers, rows, *, start="", end="", generated=""):
    """Return a landscape A4 PDF containing all matching report rows."""
    output = io.BytesIO()
    page_width, _ = landscape(A4)
    margin = 14 * mm
    document = SimpleDocTemplate(
        output, pagesize=landscape(A4), leftMargin=margin, rightMargin=margin,
        topMargin=17 * mm, bottomMargin=17 * mm,
        title=title, author="Smart Inventory",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("ReportTitle", parent=styles["Heading1"],
                                 fontName="Helvetica-Bold", fontSize=16, leading=20,
                                 textColor=colors.HexColor("#29283e"), spaceAfter=8)
    detail_style = ParagraphStyle("ReportDetail", parent=styles["Normal"],
                                  fontSize=8, leading=11, textColor=colors.HexColor("#6b7785"))
    cell_style = ParagraphStyle("ReportCell", parent=styles["Normal"],
                                fontSize=7.3, leading=9.5, wordWrap="CJK")
    header_style = ParagraphStyle("ReportHeader", parent=cell_style,
                                  fontName="Helvetica-Bold", textColor=colors.HexColor("#5b5a6d"),
                                  alignment=TA_CENTER)
    story = [Paragraph(escape(title), title_style)]
    period = f"Date range: {start or 'Any'} to {end or 'Any'}" if start or end else ""
    details = "  |  ".join(part for part in (f"Generated: {generated}" if generated else "", period) if part)
    if details:
        story.extend((Paragraph(escape(details), detail_style), Spacer(1, 9)))

    width = page_width - 2 * margin
    if len(headers) == 8:
        weights = [1.3, 0.9, 0.7, 0.9, 0.8, 0.8, 1.0, 2.4]
    elif len(headers) == 9:
        weights = [1.2, 0.8, 1.1, 0.9, 0.8, 0.9, 1.1, 1.9, 0.6]
    else:
        weights = [1] * len(headers)
    total = sum(weights)
    col_widths = [width * weight / total for weight in weights]
    cells = [[Paragraph(escape(str(value)), header_style) for value in headers]]
    cells.extend([Paragraph(escape(str(value if value is not None else "")), cell_style)
                  for value in row] for row in rows)
    if not rows:
        cells.append([Paragraph("No records found.", cell_style)] + [""] * (len(headers) - 1))

    table = LongTable(cells, colWidths=col_widths, repeatRows=1, splitInRow=1,
                      hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f2eefc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#faf9fd")]),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#ded6f2")),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#ececf3")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("SPAN", (0, 1), (-1, 1)) if not rows else ("LEFTPADDING", (0, 0), (0, 0), 5),
    ]))
    story.append(table)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#7d8093"))
        canvas.drawRightString(page_width - margin, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
