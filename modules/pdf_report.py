from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm

from modules.report_parser import qualitative_reference

# Status cell colours (Pro 6 severity): High / Low red, Slightly
# High / Slightly Low amber (#D97706), Normal green. "Present" (a
# qualitative word finding that should be Absent) is red too (Pro 12).
_STATUS_BG = {
    "High": "#DC2626", "Low": "#DC2626", "Present": "#DC2626",
    "Slightly High": "#D97706", "Slightly Low": "#D97706",
    "Normal": "#166534",
}


def _fmt(value):
    """Format a result value for PDF display: numbers with %g (198, not
    198.000000), word findings (Absent / +1) as-is."""
    if isinstance(value, (int, float)):
        return f"{value:g}"
    return str(value)


def create_pdf_report(summary):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=12*mm, leftMargin=12*mm)
    styles = getSampleStyleSheet()
    cell = ParagraphStyle("Cell", parent=styles["BodyText"], fontSize=7.5, leading=9)
    story = [
        Paragraph("MediScan AI – Medical Report Summary", styles["Title"]),
        Spacer(1, 8),
        Paragraph("Report: " + escape(str(summary["label"])), styles["Normal"]),
        Spacer(1, 12),
        Paragraph("Extracted laboratory parameters", styles["Heading2"])
    ]
    rows = [[Paragraph("<b>Parameter</b>", cell), Paragraph("<b>Value</b>", cell),
             Paragraph("<b>Unit</b>", cell), Paragraph("<b>Reference</b>", cell),
             Paragraph("<b>Status</b>", cell)]]
    for r in summary["parameters"]:
        rows.append([
            Paragraph(escape(str(r["parameter"])), cell),
            Paragraph(escape(_fmt(r["value"])), cell),
            Paragraph(escape(str(r["unit"])), cell),
            Paragraph(escape(str(r["reference_range"])), cell),
            Paragraph(escape(str(r["status"])), cell),
        ])
    if len(rows) == 1:
        rows.append([Paragraph("No parameters detected", cell), "", "", "", ""])
    table = Table(rows, repeatRows=1, colWidths=[42*mm, 20*mm, 25*mm, 55*mm, 30*mm])
    commands = [
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#123B52")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), .4, colors.HexColor("#CBD5E1")),
        ("BACKGROUND", (0,1), (-1,-1), colors.HexColor("#F8FAFC")),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
    ]
    for row_idx, result in enumerate(summary["parameters"], start=1):
        bg = _STATUS_BG.get(result.get("status", ""))
        if bg:
            commands.extend([
                ("BACKGROUND", (4, row_idx), (4, row_idx), colors.HexColor(bg)),
                ("TEXTCOLOR", (4, row_idx), (4, row_idx), colors.white),
                ("FONTNAME", (4, row_idx), (4, row_idx), "Helvetica-Bold"),
            ])
    table.setStyle(TableStyle(commands))
    story += [table]
    if summary.get("qualitative"):
        story += [Spacer(1, 10), Paragraph("Other findings (urine)", styles["Heading2"])]
        qrows = [[Paragraph("<b>Finding</b>", cell), Paragraph("<b>Result</b>", cell),
                  Paragraph("<b>Reference</b>", cell), Paragraph("<b>Status</b>", cell)]]
        for q in summary["qualitative"]:
            qrows.append([
                Paragraph(escape(str(q["parameter"])), cell),
                Paragraph(escape(str(q["value_text"])), cell),
                # Pro 6: the real reference, never a blank or generic
                # fallback — an old saved row may lack "reference".
                Paragraph(escape(str(q.get("reference") or qualitative_reference(q.get("parameter", "")))), cell),
                Paragraph(escape(str(q["status"])), cell),
            ])
        qtable = Table(qrows, repeatRows=1, colWidths=[55*mm, 30*mm, 45*mm, 42*mm])
        qcommands = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123B52")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#CBD5E1")),
            ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]
        for row_idx, q in enumerate(summary["qualitative"], start=1):
            if q.get("status") == "Present":
                qcommands.extend([
                    ("BACKGROUND", (3, row_idx), (3, row_idx), colors.HexColor("#DC2626")),
                    ("TEXTCOLOR", (3, row_idx), (3, row_idx), colors.white),
                    ("FONTNAME", (3, row_idx), (3, row_idx), "Helvetica-Bold"),
                ])
        qtable.setStyle(TableStyle(qcommands))
        story += [qtable]
    story += [Spacer(1, 16),
              Paragraph("<b>Important:</b> Values are judged against MediScan AI's built-in standard adult "
                        "reference ranges (see REFERENCE_RANGES.md); your laboratory's own range may differ "
                        "slightly. This educational tool may misread OCR text and does not diagnose. "
                        "Verify every value and unit against the original laboratory report. "
                        "Consult a qualified healthcare professional for interpretation.", styles["BodyText"])]
    doc.build(story)
    return buffer.getvalue()


def _profile_lines(profile):
    parts = []
    if profile.get("name"):
        parts.append("Patient: " + str(profile["name"]))
    details = []
    if profile.get("age"):
        details.append("Age: " + str(profile["age"]))
    if profile.get("sex"):
        details.append("Sex: " + str(profile["sex"]))
    if profile.get("blood_group"):
        details.append("Blood group: " + str(profile["blood_group"]))
    if details:
        parts.append(" | ".join(details))
    if profile.get("conditions"):
        parts.append("Known conditions: " + str(profile["conditions"]))
    if profile.get("allergies"):
        parts.append("Allergies: " + str(profile["allergies"]))
    if profile.get("doctor"):
        parts.append("Doctor: " + str(profile["doctor"]))
    return parts


def _status_cell_style(commands, row_idx, status):
    bg = _STATUS_BG.get(status)
    if bg:
        commands.extend([
            ("BACKGROUND", (4, row_idx), (4, row_idx), colors.HexColor(bg)),
            ("TEXTCOLOR", (4, row_idx), (4, row_idx), colors.white),
            ("FONTNAME", (4, row_idx), (4, row_idx), "Helvetica-Bold"),
        ])


def create_health_summary_pdf(profile, summary, lang_headings=None):
    """Downloadable AI health summary PDF across ALL saved reports.

    ``summary`` is the dict from features.build_health_summary().
    Headings stay in English (reportlab's built-in fonts cannot render
    Tamil / Hindi / Telugu script); translated heading text is shown in
    the app itself.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=12*mm, leftMargin=12*mm)
    styles = getSampleStyleSheet()
    cell = ParagraphStyle("Cell", parent=styles["BodyText"], fontSize=7.5, leading=9)
    story = [Paragraph("MediScan AI - AI Health Summary", styles["Title"]), Spacer(1, 6)]
    for line in _profile_lines(profile):
        story.append(Paragraph(escape(line), styles["Normal"]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f"Reports covered: {summary['reports']} &nbsp;|&nbsp; Parameters tracked: {summary['total_parameters']} "
        f"&nbsp;|&nbsp; Period: {summary['first_date'][:10]} to {summary['last_date'][:10]}",
        styles["Normal"]))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Summary", styles["Heading2"]))
    for line in summary["lines"]:
        story.append(Paragraph("&bull; " + escape(line), styles["BodyText"]))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Latest value of every parameter", styles["Heading2"]))
    rows = [[Paragraph("<b>Parameter</b>", cell), Paragraph("<b>Latest value</b>", cell),
             Paragraph("<b>Unit</b>", cell), Paragraph("<b>Date</b>", cell),
             Paragraph("<b>Status</b>", cell)]]
    for name in sorted(summary["parameters"]):
        # Numeric "latest" is (date, value, unit, status); a qualitative
        # word finding carries a 5th element, its reference ("Absent" /
        # "Negative" / "Normal", Pro 6). Unpacking all five into four
        # names crashed this page with ValueError whenever a urine
        # finding was saved (Pro 12 fix) — take the first four, and show
        # the reference in the Unit column so the PDF matches the screen.
        latest = summary["parameters"][name]["latest"]
        date, value, unit, status = latest[:4]
        if len(latest) > 4 and latest[4]:
            unit = f"normally {latest[4]}"
        rows.append([Paragraph(escape(name), cell), Paragraph(escape(_fmt(value)), cell),
                     Paragraph(escape(unit), cell), Paragraph(escape(date[:10]), cell),
                     Paragraph(escape(status), cell)])
    if len(rows) == 1:
        rows.append([Paragraph("No parameters recorded yet", cell), "", "", "", ""])
    table = Table(rows, repeatRows=1, colWidths=[42*mm, 28*mm, 25*mm, 32*mm, 30*mm])
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123B52")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#CBD5E1")),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]
    for i, name in enumerate(sorted(summary["parameters"]), start=1):
        _status_cell_style(commands, i, summary["parameters"][name]["latest"][3])
    table.setStyle(TableStyle(commands))
    story += [table, Spacer(1, 16),
              Paragraph("<b>Important:</b> This summary is generated from extracted report values only, judged "
                        "against MediScan AI's built-in standard adult reference ranges. "
                        "It does not diagnose, predict disease, or recommend treatment. "
                        "Verify every value against the original laboratory reports and consult a "
                        "qualified healthcare professional.", styles["BodyText"])]
    doc.build(story)
    return buffer.getvalue()


def create_doctor_pack_pdf(profile, selected_reports, summary_text, questions):
    """Doctor sharing pack: profile + chosen reports + visit questions."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=12*mm, leftMargin=12*mm)
    styles = getSampleStyleSheet()
    cell = ParagraphStyle("Cell", parent=styles["BodyText"], fontSize=7.5, leading=9)
    story = [Paragraph("MediScan AI - Report Pack for Your Doctor", styles["Title"]), Spacer(1, 6)]
    for line in _profile_lines(profile):
        story.append(Paragraph(escape(line), styles["Normal"]))
    story.append(Spacer(1, 10))
    story.append(Paragraph("Reports included", styles["Heading2"]))
    for report in selected_reports:
        story.append(Paragraph(
            f"<b>{escape(report['label'])}</b> &nbsp; ({escape(report['created_at'][:10])})", styles["Normal"]))
        rows = [[Paragraph("<b>Parameter</b>", cell), Paragraph("<b>Value</b>", cell),
                 Paragraph("<b>Unit</b>", cell), Paragraph("<b>Reference</b>", cell),
                 Paragraph("<b>Status</b>", cell)]]
        for r in report["results"]:
            rows.append([Paragraph(escape(str(r["parameter"])), cell),
                         Paragraph(escape(_fmt(r["value"])), cell),
                         Paragraph(escape(str(r.get("unit", ""))), cell),
                         Paragraph(escape(str(r.get("reference_range", ""))), cell),
                         Paragraph(escape(str(r.get("status", ""))), cell)])
        if len(rows) == 1:
            rows.append([Paragraph("No parameters detected", cell), "", "", "", ""])
        table = Table(rows, repeatRows=1, colWidths=[42*mm, 20*mm, 25*mm, 55*mm, 30*mm])
        commands = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123B52")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#CBD5E1")),
            ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]
        for i, r in enumerate(report["results"], start=1):
            _status_cell_style(commands, i, r.get("status", ""))
        table.setStyle(TableStyle(commands))
        story += [table, Spacer(1, 10)]
        if report.get("qualitative"):
            story.append(Paragraph("Other findings (urine)", styles["Heading3"]))
            qrows = [[Paragraph("<b>Finding</b>", cell), Paragraph("<b>Result</b>", cell),
                      Paragraph("<b>Reference</b>", cell), Paragraph("<b>Status</b>", cell)]]
            for q in report["qualitative"]:
                qrows.append([
                    Paragraph(escape(str(q["parameter"])), cell),
                    Paragraph(escape(str(q["value_text"])), cell),
                    Paragraph(escape(str(q.get("reference") or qualitative_reference(q.get("parameter", "")))), cell),
                    Paragraph(escape(str(q["status"])), cell),
                ])
            qtable = Table(qrows, repeatRows=1, colWidths=[55*mm, 30*mm, 45*mm, 42*mm])
            qcommands = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123B52")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
            for row_idx, q in enumerate(report["qualitative"], start=1):
                if q.get("status") == "Present":
                    qcommands.extend([
                        ("BACKGROUND", (3, row_idx), (3, row_idx), colors.HexColor("#DC2626")),
                        ("TEXTCOLOR", (3, row_idx), (3, row_idx), colors.white),
                        ("FONTNAME", (3, row_idx), (3, row_idx), "Helvetica-Bold"),
                    ])
            qtable.setStyle(TableStyle(qcommands))
            story += [qtable, Spacer(1, 10)]
    if summary_text:
        story.append(Paragraph("Visit summary", styles["Heading2"]))
        for line in summary_text.split("\n"):
            if line.strip():
                story.append(Paragraph(escape(line), styles["BodyText"]))
        story.append(Spacer(1, 8))
    if questions:
        story.append(Paragraph("Questions to discuss", styles["Heading2"]))
        for q in questions:
            story.append(Paragraph("&bull; " + escape(q), styles["BodyText"]))
        story.append(Spacer(1, 12))
    story.append(Paragraph("<b>Important:</b> Values were extracted automatically and may contain "
                           "OCR errors, and were judged against MediScan AI's built-in standard adult "
                           "reference ranges. Please verify against the original laboratory reports. "
                           "MediScan AI does not diagnose or prescribe.", styles["BodyText"]))
    doc.build(story)
    return buffer.getvalue()
