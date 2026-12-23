"""
Page 1: Ticker Input
Entry point for the app. User enters NSE ticker → AI pre-fill agent runs.
"""

import os

import streamlit as st

from dcf.ui.components.risk_flags import (
    render_cyclical_flag,
    render_graceful_degradation_banner,
    render_nbfc_flag,
    render_pledge_flag,
    render_sector_warnings,
)
from dcf.ui.session_state import init_session_state, reset_all

init_session_state()

st.title("DCF Valuation Calculator")
st.caption("Damodaran-Style Intrinsic Value Estimator for Indian Stocks (NSE/BSE)")

# ── Page help ─────────────────────────────────────────────────────────────────
with st.expander("How to use this page", expanded=False):
    st.markdown("""
**Step 1 of 5 — Enter a stock ticker to begin.**

This page fetches financial data for the company you choose and pre-fills the
valuation assumptions on the next page using AI analysis.

| Field | What to enter |
|---|---|
| **NSE Ticker Symbol** | The exchange symbol as listed on NSE (e.g. `TCS`, `RELIANCE`, `HDFCBANK`). BSE tickers are also accepted. Do **not** add the `.NS` or `.BO` suffix — the app handles that automatically. |
| **Financials** | Choose **Consolidated** for holding companies and business groups (Tata, Reliance, etc.) that have subsidiaries. Choose **Standalone** when the parent entity's numbers alone are more representative. |

**What happens when you click Fetch & Analyze →**
1. Financial data is taken from your data folder, or downloaded from **Fincrux** if the company isn't there yet (10-year P&L, balance sheet), and **Yahoo Finance** (price, beta, market cap).
2. Live **10-year G-Sec yield** is fetched from RBI to use as the risk-free rate.
3. An AI agent (Claude) analyses the financials and suggests appropriate growth rate, margin, and reinvestment assumptions.
4. Sector-specific risk flags are raised automatically:
   - **NBFC/Banking**: DCF is not ideal for financial institutions — a DDM is more appropriate.
   - **Cyclical stocks** (metals, oil, cement): last-year FCF may distort valuation; use average over a business cycle.
   - **High promoter pledge** (> 30%): elevated downside risk flag.

After fetching, proceed to the **Assumptions** page to review and adjust all inputs before running the valuation.
""")

# ── Graceful degradation banner ───────────────────────────────────────────────
missing_keys = []
if not os.getenv("ANTHROPIC_API_KEY"):
    missing_keys.append("ANTHROPIC_API_KEY")
if not os.getenv("TAVILY_API_KEY"):
    missing_keys.append("TAVILY_API_KEY")
if missing_keys:
    render_graceful_degradation_banner(missing_keys)

# ── Input form ────────────────────────────────────────────────────────────────
with st.form("ticker_form"):
    col1, col2 = st.columns([3, 1])
    with col1:
        ticker_input = st.text_input(
            "NSE Ticker Symbol",
            placeholder="e.g. TCS, RELIANCE, HDFCBANK, INFY",
            help=(
                "Enter the NSE ticker symbol exactly as listed on NSEIndia.com. "
                "Examples: TCS, RELIANCE, HDFCBANK, INFY, WIPRO, TATAMOTORS. "
                "BSE tickers are also accepted. Do not add .NS or .BO suffixes."
            ),
        ).upper().strip()
    with col2:
        consolidated = st.radio(
            "Financials",
            ["Consolidated", "Standalone"],
            horizontal=False,
            help=(
                "**Consolidated**: includes all subsidiaries — preferred for holding companies "
                "and business groups (Tata, Reliance, HDFC Group). "
                "**Standalone**: parent company only — use when subsidiaries distort the picture "
                "or for single-entity companies."
            ),
        )

    force_refresh = st.checkbox(
        "Download latest data",
        help=(
            "Companies already in the data folder are read from there without a Fincrux call. "
            "Tick this to download them again, e.g. after new results. Uses one Fincrux request."
        ),
    )

    submitted = st.form_submit_button("Fetch & Analyze →", type="primary", use_container_width=True)

if submitted and ticker_input:
    if ticker_input != st.session_state.ticker:
        reset_all()
        st.session_state.ticker = ticker_input

    st.session_state.fetch_in_progress = True

    # ── Run prefill agent ─────────────────────────────────────────────────
    progress = st.progress(0, text="Initializing...")

    from dcf.agent.graph import run_prefill
    from dcf.data.data_models import RawFinancialData

    progress.progress(10, text="Fetching financial data...")
    try:
        agent_state = run_prefill(
            ticker_input,
            consolidated=(consolidated == "Consolidated"),
            force_refresh=force_refresh,
        )
    except Exception as e:
        st.error(f"Failed to fetch data for {ticker_input}: {e}")
        st.session_state.fetch_in_progress = False
        st.stop()

    progress.progress(80, text="Processing AI suggestions...")

    raw_dict = agent_state.get("raw_data", {})
    suggestions = agent_state.get("final_suggested_inputs") or {}
    rationale = agent_state.get("rationale") or {}
    sector_warnings_agent = agent_state.get("sector_warnings", [])

    # Merge suggestions into raw data for pre-filling
    suggestions.update({
        "current_revenue": raw_dict.get("current_revenue", 0),
        "market_value_equity": raw_dict.get("market_cap", 0),
        "market_value_debt": raw_dict.get("total_debt", 0),
        "cash_and_equivalents": raw_dict.get("cash_and_equivalents", 0),
        "minority_interest": raw_dict.get("minority_interest", 0),
        "shares_outstanding": raw_dict.get("shares_outstanding", 0),
        "current_market_price": raw_dict.get("current_market_price", 0),
        "beta": raw_dict.get("beta", 1.0),
    })

    # Attempt to build RawFinancialData — non-fatal if fields missing
    try:
        raw_model = RawFinancialData(
            ticker=ticker_input,
            company_name=raw_dict.get("company_name", ticker_input),
            sector=raw_dict.get("sector", ""),
            financial_year=raw_dict.get("financial_year", ""),
            is_consolidated=raw_dict.get("is_consolidated", consolidated == "Consolidated"),
            current_revenue=float(raw_dict.get("current_revenue") or 0),
            revenue_cagr_3y=float(raw_dict.get("revenue_cagr_3y") or 0),
            revenue_cagr_5y=float(raw_dict.get("revenue_cagr_5y") or 0),
            avg_operating_margin_5y=float(raw_dict.get("avg_operating_margin_5y") or 0),
            last_operating_margin=float(raw_dict.get("last_operating_margin") or 0),
            sales_to_capital_5y=float(raw_dict.get("sales_to_capital_5y") or 0),
            sales_to_capital_overall=float(raw_dict.get("sales_to_capital_overall") or 0),
            total_debt=float(raw_dict.get("total_debt") or raw_dict.get("market_value_debt") or 0),
            cash_and_equivalents=float(raw_dict.get("cash_and_equivalents") or 0),
            minority_interest=float(raw_dict.get("minority_interest") or 0),
            shares_outstanding=float(raw_dict.get("shares_outstanding") or 0),
            current_market_price=float(raw_dict.get("current_market_price") or 0),
            market_cap=float(raw_dict.get("market_cap") or 0),
            beta=float(raw_dict.get("beta") or 1.0),
            beta_source=raw_dict.get("beta_source") or "",
            risk_free_rate=float(raw_dict.get("risk_free_rate") or 0.07),
            equity_risk_premium=float(raw_dict.get("erp") or 0.08),
            promoter_holding=float(raw_dict.get("promoter_holding") or 0),
            promoter_pledge_pct=float(raw_dict.get("promoter_pledge_pct") or 0),
            roe=float(raw_dict.get("roe") or 0),
            roce=float(raw_dict.get("roce") or 0),
            debt_to_equity=float(raw_dict.get("debt_to_equity") or 0),
            data_sources=raw_dict.get("data_sources", []),
            fetch_timestamp=raw_dict.get("fetch_timestamp", ""),
            fetch_errors=raw_dict.get("fetch_errors", []),
        )
        st.session_state.raw_data = raw_model
    except Exception:
        st.session_state.raw_data = None

    st.session_state.agent_suggestions = suggestions
    st.session_state.loaded_inputs = None   # fresh data replaces a loaded run's values
    st.session_state.agent_rationale = rationale
    st.session_state.warnings = sector_warnings_agent
    st.session_state.fetch_in_progress = False

    progress.progress(100, text="Done!")

    # ── Success header ─────────────────────────────────────────────────────
    company_name = raw_dict.get("company_name", ticker_input)
    sector = raw_dict.get("sector", "")
    if "fincrux" in raw_dict.get("data_sources", []):
        st.success(f"✓ Loaded: **{company_name}** | Sector: {sector or 'Unknown'}")
        origin = "data folder" if raw_dict["statements_from_cache"] else "Fincrux API"
        basis = "consolidated" if raw_dict["is_consolidated"] else "standalone"
        st.caption(
            f"Statements: {raw_dict['financial_year']} {basis}, from the {origin} "
            f"(downloaded {raw_dict['statements_fetched_at'][:10]})"
        )
        for warning in raw_dict["data_warnings"]:
            st.warning(warning)
        for note in raw_dict["data_notes"]:
            st.caption(f"• {note}")
    else:
        st.error(
            f"No financial statements for {ticker_input}, so revenue and margins are not "
            "pre-filled. See the data fetch warnings below, or enter them by hand."
        )

    # ── Sector-specific warning banners ───────────────────────────────────
    if sector_warnings_agent:
        render_sector_warnings(sector_warnings_agent)

    raw = st.session_state.raw_data
    if raw:
        sector_lower = sector.lower()
        if any(s in sector_lower for s in ["bank", "nbfc", "financial"]):
            render_nbfc_flag(company_name)
        cyclical = ["metal", "steel", "oil", "coal", "cement", "building materials"]
        if any(s in sector_lower for s in cyclical):
            render_cyclical_flag(company_name)
        if raw.promoter_pledge_pct > 0.30:
            render_pledge_flag(company_name, raw.promoter_pledge_pct)

    # ── Fetch errors (non-fatal) ───────────────────────────────────────────
    if raw_dict.get("fetch_errors"):
        with st.expander("Data fetch warnings (non-fatal)"):
            for err in raw_dict["fetch_errors"]:
                st.caption(f"• {err}")

    st.info("Proceed to the **Assumptions** page to review and adjust inputs →")

elif submitted and not ticker_input:
    st.warning("Please enter a ticker symbol.")

# ── Show current state if already fetched ────────────────────────────────────
elif st.session_state.ticker and st.session_state.raw_data:
    raw = st.session_state.raw_data
    st.success(f"Currently loaded: **{raw.company_name}** ({st.session_state.ticker}) | {raw.sector}")
    if st.button("Clear & Start Over"):
        reset_all()
        st.rerun()
