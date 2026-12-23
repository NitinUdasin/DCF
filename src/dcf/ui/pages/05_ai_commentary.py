"""
Page 5: AI Commentary
Generates a 400-word investment narrative via Claude.
Shows bull/bear arguments and exports to PDF.
"""

import os

import streamlit as st

from dcf.agent.commentary_text import tidy_commentary
from dcf.ui.session_state import init_session_state

init_session_state()

st.title("AI Investment Commentary")

result = st.session_state.valuation_result
inputs = st.session_state.dcf_inputs
scenarios = st.session_state.scenarios

if result is None or inputs is None:
    st.info("Run the DCF valuation on the **Assumptions** page first.")
    st.stop()

# ── Page help ─────────────────────────────────────────────────────────────────
with st.expander("How to use this page", expanded=False):
    st.markdown("""
**Step 5 of 5 — Generate an AI-written investment narrative and export a PDF report.**

This page uses **Claude** (Anthropic's AI) to write a structured investment
commentary based on the DCF results, scenario analysis, and any sector warnings.

**What the commentary includes:**
- Summary of the valuation (intrinsic value vs market price, margin of safety)
- Analysis of key assumptions (growth rate, margin, WACC)
- Discussion of terminal value dependency
- Interpretation of Bear/Base/Bull scenario spread
- Risk factors and qualitative considerations

**Bull & Bear Arguments:**
The AI extracts structured arguments for and against the investment thesis.
These are displayed separately below the narrative for quick reference.

**PDF Export:**
Downloads a formatted report combining:
- Valuation summary table
- Forecast table (year-by-year projections)
- AI commentary
- Bull and Bear arguments

**Requirements:**
- `ANTHROPIC_API_KEY` must be set in your `.env` file for AI generation to work.
- If the API key is not set, you will see a warning and commentary cannot be generated.

**Note:** The AI commentary is for analytical purposes only and does not constitute
financial advice. Always verify assumptions and conduct independent research.
""")

if not os.getenv("ANTHROPIC_API_KEY"):
    st.warning(
        "ANTHROPIC_API_KEY not set. AI commentary requires the Anthropic API. "
        "Set it in `.env` and restart the app."
    )

# ── Generate Commentary ───────────────────────────────────────────────────────
col_btn, col_hint = st.columns([2, 5])
with col_btn:
    generate = st.button(
        "Generate Commentary",
        type="primary",
        help=(
            "Calls Claude to write a ~400-word investment narrative based on your DCF results. "
            "Requires ANTHROPIC_API_KEY to be set. Takes 10–20 seconds."
        ),
    )
with col_hint:
    st.caption("Uses Claude claude-sonnet-4-6 to write an investment narrative based on the DCF results.")

if generate:
    from dcf.agent.graph import run_commentary

    # Build scenarios summary text
    scenarios_summary = ""
    if scenarios:
        for s in scenarios:
            iv = s.result.intrinsic_value_per_share
            mos = s.result.margin_of_safety
            scenarios_summary += f"**{s.name}**: IV ₹{iv:,.0f}/share, MoS {mos:.1%}\n"

    # Serialize ValuationResult for the agent
    result_dict = {
        "intrinsic_value_per_share": result.intrinsic_value_per_share,
        "current_market_price": result.current_market_price,
        "margin_of_safety": result.margin_of_safety,
        "wacc": result.wacc,
        "cost_of_equity": result.cost_of_equity,
        "tv_as_pct_of_ev": result.tv_as_pct_of_ev,
        "warnings": result.warnings,
    }
    raw_dict = {
        "ticker": inputs.ticker,
        "company_name": inputs.company_name,
        "sector": inputs.sector,
        "stable_growth_rate": inputs.stable_growth_rate,
        "revenue_growth_rate": inputs.revenue_growth_rate,
        "operating_margin": inputs.operating_margin,
    }

    with st.spinner("Claude is analyzing your DCF model..."):
        commentary_state = run_commentary(
            valuation_result_dict=result_dict,
            raw_data=raw_dict,
            scenarios_summary=scenarios_summary,
            sector_warnings=result.warnings,
        )

    st.session_state.commentary = commentary_state.get("commentary_markdown", "")
    st.session_state["bull_arguments"] = commentary_state.get("bull_arguments", [])
    st.session_state["bear_arguments"] = commentary_state.get("bear_arguments", [])

    if st.session_state.current_run_id and os.getenv("ANTHROPIC_API_KEY"):
        from dcf.data.run_store import RunStoreError, add_commentary
        try:
            add_commentary(
                st.session_state.current_run_id,
                st.session_state.commentary,
                st.session_state["bull_arguments"],
                st.session_state["bear_arguments"],
            )
        except RunStoreError as e:
            st.warning(f"The commentary isn't in the saved run. {e}")

# ── Display Commentary ────────────────────────────────────────────────────────
# Runs saved by older versions can end in empty code blocks
commentary = tidy_commentary(st.session_state.get("commentary") or "")
if commentary:
    st.markdown(commentary)
    st.divider()

    bull_args = st.session_state.get("bull_arguments", [])
    bear_args = st.session_state.get("bear_arguments", [])

    if bull_args or bear_args:
        b_col, br_col = st.columns(2)
        with b_col:
            st.markdown("### Bull Arguments")
            st.caption("Reasons the stock may be undervalued or have upside potential.")
            for point in bull_args:
                st.markdown(f"- {point}")
        with br_col:
            st.markdown("### Bear Arguments")
            st.caption("Risks and reasons the stock may be overvalued or face downside.")
            for point in bear_args:
                st.markdown(f"- {point}")

    st.divider()

    # ── PDF Export ────────────────────────────────────────────────────────
    if st.button(
        "Download Report (PDF)",
        help=(
            "Generates a PDF containing the valuation summary, forecast table, "
            "AI commentary, and bull/bear arguments. "
            "File is named DCF_{ticker}_{FY}.pdf."
        ),
    ):
        try:
            from dcf.ui.pdf_export import generate_pdf_report
            pdf_bytes = generate_pdf_report(inputs, result, commentary, bull_args, bear_args)
            st.download_button(
                label="Download PDF",
                data=pdf_bytes,
                file_name=f"DCF_{inputs.ticker}_{inputs.financial_year}.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(f"PDF generation failed: {e}")

    # ── Data sources ──────────────────────────────────────────────────────
    raw = st.session_state.raw_data
    if raw:
        st.caption(
            f"Data sources: {', '.join(raw.data_sources) or 'manual input'} | "
            f"Fetched: {raw.fetch_timestamp[:10] if raw.fetch_timestamp else 'N/A'}"
        )
