"""
PDF report generator using ReportLab.
Exports DCF valuation results to a professional one-page summary PDF.
"""

from __future__ import annotations

from io import BytesIO
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dcf.engine.valuation import ValuationResult
    from dcf.inputs.input_schema import DCFInputs


def generate_pdf_report(
    inputs: DCFInputs,
    result: ValuationResult,
    commentary: str,
    bull_arguments: list[str],
    bear_arguments: list[str],
) -> bytes:
    """
    Generates a PDF report summarizing the DCF valuation.
    Returns raw PDF bytes ready for st.download_button().
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("title", fontSize=18, fontName="Helvetica-Bold", spaceAfter=6)
    h2_style = ParagraphStyle("h2", fontSize=13, fontName="Helvetica-Bold", spaceAfter=4, spaceBefore=12)
    body_style = ParagraphStyle("body", fontSize=9, fontName="Helvetica", spaceAfter=4, leading=13)
    caption_style = ParagraphStyle("caption", fontSize=8, fontName="Helvetica", textColor=colors.grey)

    india_green = colors.HexColor("#2ca02c")
    india_red = colors.HexColor("#d62728")
    india_blue = colors.HexColor("#1f77b4")

    story = []

    # ── Header ───────────────────────────────────────────────────────────────
    story.append(Paragraph(f"DCF Valuation Report: {inputs.company_name}", title_style))
    story.append(Paragraph(
        f"Ticker: {inputs.ticker} | Sector: {inputs.sector} | "
        f"FY: {inputs.financial_year} | Method: Damodaran FCFF",
        caption_style,
    ))
    story.append(HRFlowable(width="100%", thickness=1, color=india_blue, spaceAfter=10))

    # ── KPI Table ─────────────────────────────────────────────────────────────
    story.append(Paragraph("Valuation Summary", h2_style))
    mos = result.margin_of_safety
    mos_color = india_green if mos >= 0 else india_red
    kpi_data = [
        ["Metric", "Value"],
        ["Intrinsic Value / Share", f"₹{result.intrinsic_value_per_share:,.2f}"],
        ["Current Market Price", f"₹{result.current_market_price:,.2f}"],
        ["Margin of Safety", f"{mos:.1%} ({'Undervalued' if mos >= 0 else 'Overvalued'})"],
        ["Enterprise Value", f"₹{result.enterprise_value:,.0f} Cr"],
        ["Equity Value", f"₹{result.equity_value:,.0f} Cr"],
        ["WACC (Growth Phase)", f"{result.wacc:.2%}"],
        ["Stable WACC (Terminal)", f"{result.stable_wacc:.2%}"],
        ["Cost of Equity", f"{result.cost_of_equity:.2%}"],
        ["Terminal Value % of EV", f"{result.tv_as_pct_of_ev:.0%}"],
    ]
    kpi_table = Table(kpi_data, colWidths=[8 * cm, 8 * cm])
    kpi_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), india_blue),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(kpi_table)
    story.append(Spacer(1, 0.4 * cm))

    # ── Key Assumptions ───────────────────────────────────────────────────────
    story.append(Paragraph("Key Assumptions", h2_style))
    assumptions_data = [
        ["Parameter", "Value"],
        ["Revenue Growth (Year 1)", f"{inputs.revenue_growth_rate:.1%}"],
        ["Terminal Growth Rate", f"{inputs.stable_growth_rate:.1%}"],
        ["Operating Margin (EBIT%)", f"{inputs.operating_margin:.1%}"],
        ["Tax Rate", f"{inputs.tax_rate:.2%}"],
        ["Risk-Free Rate (G-Sec)", f"{inputs.risk_free_rate:.2%}"],
        ["India ERP", f"{inputs.equity_risk_premium:.2%}"],
        ["Beta (vs Nifty 50)", f"{inputs.beta:.2f}"],
        ["Projection Years", str(inputs.projection_years)],
    ]
    assumptions_table = Table(assumptions_data, colWidths=[8 * cm, 8 * cm])
    assumptions_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), india_blue),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(assumptions_table)
    story.append(Spacer(1, 0.4 * cm))

    # ── Commentary ────────────────────────────────────────────────────────────
    if commentary:
        story.append(Paragraph("Investment Commentary", h2_style))
        # Strip markdown formatting for PDF
        import re
        clean_commentary = re.sub(r"\*\*(.*?)\*\*", r"\1", commentary)
        clean_commentary = re.sub(r"#{1,3}\s", "", clean_commentary)
        for para in clean_commentary.split("\n\n"):
            if para.strip():
                story.append(Paragraph(para.strip(), body_style))

    # ── Bull / Bear ───────────────────────────────────────────────────────────
    if bull_arguments or bear_arguments:
        story.append(Paragraph("Bull vs Bear Arguments", h2_style))
        bull_text = "<br/>".join(f"• {a}" for a in bull_arguments) or "—"
        bear_text = "<br/>".join(f"• {a}" for a in bear_arguments) or "—"
        bb_data = [
            [Paragraph("<b>Bull Arguments</b>", body_style), Paragraph("<b>Bear Arguments</b>", body_style)],
            [Paragraph(bull_text, body_style), Paragraph(bear_text, body_style)],
        ]
        bb_table = Table(bb_data, colWidths=[8 * cm, 8 * cm])
        bb_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#e6ffe6")),
            ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#ffe6e6")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(bb_table)

    # ── Footer ────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.5 * cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey))
    story.append(Paragraph(
        "This report is generated by the DCF Investment Calculator. "
        "It is for informational purposes only and does not constitute financial advice. "
        "All values in ₹ Crores unless stated otherwise.",
        caption_style,
    ))

    doc.build(story)
    return buffer.getvalue()
