"""
Page 2: DCF Assumptions
All DCFInputs fields editable by user. AI suggestions pre-filled.
Live WACC and Cost of Equity display updates as sliders change.
"""

import streamlit as st

from dcf.engine.cost_of_capital import compute_cost_of_equity, compute_wacc
from dcf.inputs.input_schema import DCFInputs, ReinvestmentMethod, TerminalValueMethod
from dcf.ui.session_state import get_india_defaults, init_session_state, reset_valuation

init_session_state()

st.title("DCF Assumptions")

if not st.session_state.ticker:
    st.info("Start by entering a ticker on the **Ticker Input** page.")
    st.stop()

defaults = get_india_defaults()
suggestions = st.session_state.agent_suggestions
rationale = st.session_state.agent_rationale
raw = st.session_state.raw_data

# ── Page help ─────────────────────────────────────────────────────────────────
with st.expander("How to use this page", expanded=False):
    st.markdown("""
**Step 2 of 5 — Review and adjust every DCF input before running the valuation.**

Fields are pre-filled from Screener.in/Yahoo Finance data and AI suggestions.
You can override any value. The live **WACC** display at the bottom of each
section updates as you change sliders.

**Key rules to follow:**
- Terminal growth rate must be **below the risk-free rate** (Damodaran hard constraint).
- Terminal growth should not exceed **7%** — India's long-run nominal GDP growth ceiling.
- WACC must exceed the terminal growth rate for the Gordon Growth Model to work.
- Tax rate should be **25.17%** (new regime) or **34.944%** (old regime) for most Indian companies.

**Sections on this page:**

| Section | What it covers |
|---|---|
| **Revenue & Margin** | How fast the company grows, its profitability margin, tax rate, and forecast horizon |
| **Reinvestment** | How much capital the company needs to reinvest to sustain growth |
| **Capital Structure** | Market value of equity and debt, cost of debt, and cash on hand |
| **Cost of Capital (CAPM)** | Risk-free rate, equity risk premium, and beta to compute WACC |
| **Shares** | Share count and current market price to compute intrinsic value per share |
| **Terminal Value Method** | How to value the company beyond the explicit forecast period |

AI rationale for each suggestion is available at the bottom of the page.
""")

# ── Helper: get pre-filled value ─────────────────────────────────────────────
def _s(key: str, fallback):
    return suggestions.get(key, fallback)


def _s_rate(key: str, fallback: float) -> float:
    """Get a rate suggestion, normalizing from percentage integer if needed.
    AI may return 5.5 meaning 5.5% instead of 0.055. Any value >1.0 is treated
    as already-in-percent and divided by 100.
    """
    val = float(suggestions.get(key, fallback))
    if val > 1.0:
        val = val / 100
    return val


# ── Revenue & Margins ─────────────────────────────────────────────────────────
st.subheader("Revenue & Margin Assumptions")
col1, col2 = st.columns(2)

with col1:
    current_revenue = st.number_input(
        "Current Revenue (₹ Cr)",
        min_value=0.0,
        value=float(_s("current_revenue", raw.current_revenue if raw else 1000.0)),
        step=100.0,
        help=(
            "Last full financial year revenue in ₹ Crores. "
            "For consolidated statements this is the group's total revenue. "
            "Auto-fetched from Screener.in — verify against the company's annual report."
        ),
    )

    revenue_growth_rate = st.slider(
        "Revenue Growth Rate — Year 1 (%)",
        min_value=0.0, max_value=50.0,
        value=min(_s_rate("revenue_growth_rate", 0.15) * 100, 50.0),
        step=0.5,
        help=(
            "Expected revenue growth in the first forecast year. "
            "The model linearly decays this rate toward the terminal growth rate over the projection period. "
            "AI suggestion is based on the company's 3-year and 5-year revenue CAGR from Screener.in. "
            "Typical range: high-growth IT/pharma 15–25%, mature FMCG/utility 5–10%."
        ),
    ) / 100

    _sgr_max = float(defaults["risk_free_rate"]) * 100
    stable_growth_rate = st.slider(
        "Stable/Terminal Growth Rate (%)",
        min_value=0.0, max_value=_sgr_max,
        value=min(_s_rate("stable_growth_rate", 0.06) * 100, _sgr_max),
        step=0.25,
        help=(
            "The perpetual growth rate after the explicit forecast period ends. "
            "**Hard constraint (Damodaran):** must not exceed the risk-free rate (10-yr G-Sec yield). "
            "**India ceiling:** ~7%, aligned with long-run nominal GDP growth. "
            "Conservative base: 5–6%. Optimistic: 6.5–7%."
        ),
    ) / 100

with col2:
    operating_margin = st.slider(
        "Operating Margin / EBIT % (%)",
        min_value=0.0, max_value=60.0,
        value=min(_s_rate("operating_margin", 0.18) * 100, 60.0),
        step=0.5,
        help=(
            "EBIT as a percentage of revenue (pre-tax operating profit margin). "
            "EBIT = Revenue × Operating Margin. "
            "AI suggestion uses the company's 5-year average operating margin. "
            "For cyclical sectors, consider using an average over a full business cycle "
            "rather than the most recent year."
        ),
    ) / 100

    tax_regime = st.selectbox(
        "Tax Regime",
        options=["New Regime (25.17%)", "Old Regime (34.944%)", "Custom"],
        index=0,
        help=(
            "Indian corporate tax rate to use in the DCF model. "
            "**New Regime (25.17%):** effective rate under Section 115BAA — "
            "base 22% + 7% surcharge + 4% cess. Most large-cap companies have opted in. "
            "**Old Regime (34.944%):** base 30% + surcharges — applicable to companies "
            "that have not opted for the new regime. "
            "**Custom:** enter your own effective tax rate (e.g. for SEZ-exempt companies "
            "or those with significant MAT credits)."
        ),
    )
    if tax_regime == "New Regime (25.17%)":
        tax_rate = 0.2517
    elif tax_regime == "Old Regime (34.944%)":
        tax_rate = 0.34944
    else:
        tax_rate = st.number_input(
            "Custom Tax Rate (%)", 0.0, 50.0, 25.0, 0.5,
            help="Enter effective tax rate as a percentage (e.g. 20.0 for 20%).",
        ) / 100

    projection_years = st.radio(
        "Projection Period",
        [5, 10],
        index=1,
        horizontal=True,
        help=(
            "Number of years to explicitly forecast free cash flows before applying the terminal value. "
            "**10 years** is the Damodaran standard — used for most companies. "
            "**5 years** is appropriate for mature, low-growth businesses or when long-range "
            "forecasting is unreliable (e.g. highly regulated sectors, cyclicals)."
        ),
    )

# ── Reinvestment ──────────────────────────────────────────────────────────────
st.subheader("Reinvestment")

with st.expander("What is reinvestment and which method should I use?", expanded=False):
    st.markdown("""
Reinvestment measures how much capital the company must deploy each year to sustain its growth.
It is subtracted from NOPAT to arrive at FCFF:

> **FCFF = NOPAT − Reinvestment**

**Sales-to-Capital Ratio** (recommended for most companies):
- Reinvestment = ΔRevenue / Sales-to-Capital Ratio
- The ratio measures how much revenue is generated per rupee of invested capital.
- Capital-light sectors (IT services, FMCG): ratio of 3–5x. Capital-heavy (infra, manufacturing): 0.8–1.5x.
- Source: compute as Revenue ÷ (Debt + Equity − Cash) from the balance sheet.

**Reinvestment Rate** (simpler, good for stable-margin businesses):
- Reinvestment = NOPAT × Reinvestment Rate
- Equivalent to: Reinvestment Rate = Growth ÷ ROIC
- If ROIC = 20% and growth = 15%, reinvestment rate = 75% of NOPAT.
""")

reinv_method_label = st.radio(
    "Reinvestment Method",
    ["Sales-to-Capital Ratio", "Reinvestment Rate (% of NOPAT)"],
    horizontal=True,
    help=(
        "Choose how reinvestment is estimated. "
        "Sales-to-Capital is more grounded in balance sheet data; "
        "Reinvestment Rate is simpler but less sensitive to capital efficiency changes."
    ),
)

reinv_col1, reinv_col2 = st.columns(2)
if reinv_method_label.startswith("Sales"):
    reinvestment_method = ReinvestmentMethod.SALES_TO_CAPITAL
    with reinv_col1:
        sales_to_capital_ratio = st.number_input(
            "Sales-to-Capital Ratio",
            min_value=0.1, value=float(_s("sales_to_capital_ratio", 2.5)), step=0.1,
            help=(
                "Revenue ÷ Invested Capital. Invested Capital = Total Debt + Equity − Cash. "
                "Higher ratio = more capital-efficient (asset-light). "
                "Benchmarks: IT services 3–5x, FMCG 2–4x, "
                "Auto/manufacturing 1–2x, Infra/utilities 0.5–1x."
            ),
        )
    reinvestment_rate = None
else:
    reinvestment_method = ReinvestmentMethod.REINVESTMENT_RATE
    with reinv_col1:
        reinvestment_rate = st.slider(
            "Reinvestment Rate (% of NOPAT)", 0.0, 100.0,
            min(_s_rate("reinvestment_rate", 0.30) * 100, 100.0), 1.0,
            help=(
                "Percentage of after-tax operating profit (NOPAT) that must be reinvested "
                "to fund the projected growth. "
                "Formula: Reinvestment Rate = Growth Rate ÷ ROIC. "
                "Example: if growth = 15% and ROIC = 20%, reinvestment rate = 75%. "
                "High ROIC companies (IT, pharma) have low reinvestment rates. "
                "Capital-intensive companies (utilities, infra) have high rates (60–90%)."
            ),
        ) / 100
    sales_to_capital_ratio = None

# ── Capital Structure ─────────────────────────────────────────────────────────
st.subheader("Capital Structure")
cap_col1, cap_col2, cap_col3 = st.columns(3)

with cap_col1:
    market_value_equity = st.number_input(
        "Market Cap (₹ Cr)",
        min_value=0.0,
        value=float(_s("market_value_equity", raw.market_cap if raw else 10000.0)),
        step=100.0,
        help=(
            "Current market capitalisation in ₹ Crores. Used to compute equity weight in WACC. "
            "Auto-fetched from Yahoo Finance. Formula: Market Cap = Share Price × Shares Outstanding. "
            "This is the **market value** of equity, not book value."
        ),
    )
    market_value_debt = st.number_input(
        "Total Debt (₹ Cr)",
        min_value=0.0,
        value=float(_s("market_value_debt", raw.total_debt if raw else 0.0)),
        step=100.0,
        help=(
            "Total interest-bearing debt in ₹ Crores (short-term + long-term borrowings). "
            "For DCF, use **market value** of debt. For most Indian companies "
            "trading near par, book value is a reasonable proxy. "
            "Source: Balance Sheet → 'Borrowings'. Exclude trade payables and provisions."
        ),
    )

with cap_col2:
    cost_of_debt = st.slider(
        "Pre-tax Cost of Debt (%)", 5.0, 20.0,
        min(max(_s_rate("cost_of_debt", 0.08) * 100, 5.0), 20.0), 0.25,
        help=(
            "The interest rate the company pays on its debt, before tax. "
            "Estimate as: Total Finance Costs ÷ Average Total Debt from the P&L and Balance Sheet. "
            "Alternatively, use the yield-to-maturity of the company's latest NCD/bond. "
            "After-tax cost = Pre-tax Cost × (1 − Tax Rate). "
            "Typical range: 7–12% for investment-grade Indian companies."
        ),
    ) / 100
    cash_and_equivalents = st.number_input(
        "Cash & Equivalents (₹ Cr)",
        min_value=0.0,
        value=float(_s("cash_and_equivalents", raw.cash_and_equivalents if raw else 0.0)),
        step=100.0,
        help=(
            "Cash, liquid investments, and short-term deposits in ₹ Crores. "
            "Added back to enterprise value to compute equity value: "
            "Equity Value = EV − Debt − Minority Interest + Cash. "
            "Use the most recent balance sheet figure."
        ),
    )

with cap_col3:
    minority_interest = st.number_input(
        "Minority Interest (₹ Cr)",
        min_value=0.0,
        value=float(_s("minority_interest", raw.minority_interest if raw else 0.0)),
        step=10.0,
        help=(
            "Value of non-controlling interests in subsidiaries, in ₹ Crores. "
            "Relevant only for **consolidated** financials. "
            "Subtracted from equity value because these shareholders own part of the "
            "enterprise but not the parent company's equity. "
            "Source: Balance Sheet → 'Minority Interest' or 'Non-controlling Interests'."
        ),
    )

# ── CAPM ─────────────────────────────────────────────────────────────────────
st.subheader("Cost of Capital (CAPM)")

with st.expander("Understanding CAPM and WACC", expanded=False):
    st.markdown("""
**Cost of Equity (CAPM):**
> CoE = Risk-Free Rate + Beta × Equity Risk Premium

**WACC:**
> WACC = (Equity Weight × CoE) + (Debt Weight × Cost of Debt × (1 − Tax Rate))

The **terminal phase** uses a stable beta of **1.0** (Damodaran mean-reversion assumption) —
all mature companies converge to market-average risk. This produces a slightly different
stable-phase WACC from the growth-phase WACC shown in the live display.

**Rule of thumb:** WACC for a typical large-cap Indian company = 11–14%.
""")

capm_col1, capm_col2, capm_col3 = st.columns(3)

with capm_col1:
    risk_free_rate = st.number_input(
        "Risk-Free Rate — 10yr G-Sec (%)",
        min_value=3.0, max_value=15.0,
        value=float(defaults["risk_free_rate"]) * 100,
        step=0.05,
        help=(
            "The yield on 10-year Indian Government Securities (G-Sec), used as the risk-free rate. "
            "Auto-fetched live from market data (cached for 24 hours). "
            "Represents the return an investor can earn with zero default risk. "
            "Current range: 6.5–7.5%. Source: RBI / NSE bond market data."
        ),
    ) / 100

with capm_col2:
    equity_risk_premium = st.number_input(
        "India Equity Risk Premium (%)",
        min_value=4.0, max_value=15.0,
        value=float(defaults["erp"]) * 100,
        step=0.25,
        help=(
            "The additional return investors demand over the risk-free rate for investing in Indian equities. "
            "Damodaran's January 2025 estimate for India: ~8.0% "
            "(mature market ERP ~4.6% + India country risk premium ~3.4%). "
            "Updated annually at: pages.stern.nyu.edu/~adamodar/. "
            "Use 7–9% as a reasonable range."
        ),
    ) / 100

with capm_col3:
    beta = st.number_input(
        "Beta (vs Nifty 50)",
        min_value=0.1, max_value=4.0,
        value=float(_s("beta", raw.beta if raw else 1.0)),
        step=0.05,
        help=(
            "Measures how sensitive the stock's returns are relative to the Nifty 50. "
            "Beta = 1.0: moves in line with the market. "
            "Beta > 1.0: more volatile than the market (e.g. small-cap, cyclical). "
            "Beta < 1.0: less volatile (e.g. FMCG, utilities, pharma). "
            "Auto-computed via OLS regression of 3-year monthly returns vs Nifty 50. "
            "The **terminal phase** always uses beta = 1.0 (Damodaran mean-reversion)."
        ),
    )

# ── Live WACC display ─────────────────────────────────────────────────────────
coe_live = compute_cost_of_equity(risk_free_rate, beta, equity_risk_premium)
wacc_live = compute_wacc(coe_live, cost_of_debt, tax_rate, market_value_equity, market_value_debt)

kpi1, kpi2, kpi3 = st.columns(3)
kpi1.metric(
    "Cost of Equity (CAPM)", f"{coe_live:.2%}",
    help="Risk-Free Rate + Beta × ERP",
)
kpi2.metric(
    "WACC", f"{wacc_live:.2%}",
    help="Weighted average of equity and after-tax debt costs",
)
kpi3.metric(
    "WACC − Terminal g", f"{wacc_live - stable_growth_rate:.2%}",
    delta="OK" if wacc_live > stable_growth_rate + 0.01 else "Too tight",
    delta_color="normal" if wacc_live > stable_growth_rate + 0.01 else "inverse",
    help=(
        "This spread is the denominator of the Gordon Growth Model terminal value formula. "
        "Must be > 0. Values below 1% make terminal value extremely sensitive to small changes."
    ),
)

# ── Shares ────────────────────────────────────────────────────────────────────
st.subheader("Shares & Market Price")
share_col1, share_col2 = st.columns(2)
with share_col1:
    shares_outstanding = st.number_input(
        "Shares Outstanding (Crores)",
        min_value=0.01,
        value=float(_s("shares_outstanding", raw.shares_outstanding if raw else 10.0)),
        step=0.1,
        help=(
            "Total number of equity shares outstanding, in Crores (1 Crore = 10 million). "
            "Used to convert equity value from ₹ Crores to ₹ per share: "
            "IV/share = Equity Value (₹ Cr) ÷ Shares Outstanding (Cr). "
            "Auto-fetched from Yahoo Finance. Verify against the company's latest shareholding pattern."
        ),
    )
with share_col2:
    current_market_price = st.number_input(
        "Current Market Price (₹/share)",
        min_value=0.01,
        value=float(_s("current_market_price", raw.current_market_price if raw else 100.0)),
        step=1.0,
        help=(
            "The latest traded price of the stock on NSE/BSE in ₹ per share. "
            "Used to compute the **Margin of Safety**: "
            "MoS = (Intrinsic Value − Market Price) ÷ Intrinsic Value. "
            "Positive MoS = undervalued. Negative = overvalued relative to your DCF estimate."
        ),
    )

# ── Terminal Value ────────────────────────────────────────────────────────────
st.subheader("Terminal Value Method")

with st.expander("Which terminal value method should I use?", expanded=False):
    st.markdown("""
Terminal value represents the company's value **beyond the explicit forecast period**,
and typically accounts for 50–80% of total enterprise value for Indian growth stocks.

**Perpetual Growth Model (Gordon Growth Model)** — recommended default:
> TV = Terminal FCFF / (WACC − g)

The terminal FCFF is computed using Damodaran's ROIC-consistent reinvestment approach:
> Terminal FCFF = Stable NOPAT × (1 − Stable Growth / ROIC_stable)

This prevents artificially high FCFFs by ensuring reinvestment matches assumed growth.

**Exit EV/EBITDA Multiple** — useful as a cross-check:
> TV = Last-year EBIT × Exit Multiple

Choose a multiple consistent with what comparable mature companies in the sector
trade at: IT services 18–25x, FMCG 25–35x, Auto 8–12x, Utilities 8–12x, Banks (avoid DCF).
""")

tv_method_label = st.radio(
    "Terminal Value Method",
    ["Perpetual Growth (Gordon Growth Model)", "Exit EV/EBITDA Multiple"],
    horizontal=True,
    help=(
        "Perpetual Growth is the theoretically rigorous Damodaran approach. "
        "Exit Multiple is a market-based cross-check. "
        "Run both and compare to triangulate intrinsic value."
    ),
)
tv_method = (
    TerminalValueMethod.PERPETUAL_GROWTH
    if "Perpetual" in tv_method_label
    else TerminalValueMethod.EXIT_MULTIPLE
)
exit_ebitda_multiple = None
if tv_method == TerminalValueMethod.EXIT_MULTIPLE:
    exit_ebitda_multiple = st.number_input(
        "EV/EBITDA Exit Multiple",
        5.0, 50.0, 12.0, 0.5,
        help=(
            "The EV/EBIT multiple at which you expect the company to be valued at the end of "
            "the forecast period. Use sector-comparable trading multiples. "
            "Sector benchmarks (approximate): IT 18–25x, FMCG 25–35x, "
            "Auto 8–12x, Pharma 15–22x, Infra 10–15x, Cement 10–14x. "
            "Note: the model uses last-year EBIT (not EBITDA) as the proxy since D&A is not separately modelled."
        ),
    )

# ── AI Rationale ──────────────────────────────────────────────────────────────
if rationale:
    with st.expander("AI Rationale for Suggestions"):
        for field_name, reason in rationale.items():
            if reason:
                st.markdown(f"**{field_name.replace('_', ' ').title()}**: {reason}")

# ── Build DCFInputs and proceed ───────────────────────────────────────────────
if st.button("Run DCF Valuation →", type="primary", use_container_width=True):
    reset_valuation()
    dcf_inputs = DCFInputs(
        ticker=st.session_state.ticker,
        company_name=raw.company_name if raw else st.session_state.ticker,
        financial_year=raw.financial_year if raw else "FY25",
        use_consolidated=True,
        current_revenue=current_revenue,
        revenue_growth_rate=revenue_growth_rate,
        stable_growth_rate=stable_growth_rate,
        operating_margin=operating_margin,
        tax_rate=tax_rate,
        reinvestment_method=reinvestment_method,
        reinvestment_rate=reinvestment_rate,
        sales_to_capital_ratio=sales_to_capital_ratio,
        market_value_equity=market_value_equity,
        market_value_debt=market_value_debt,
        cost_of_debt=cost_of_debt,
        cash_and_equivalents=cash_and_equivalents,
        minority_interest=minority_interest,
        risk_free_rate=risk_free_rate,
        equity_risk_premium=equity_risk_premium,
        beta=beta,
        shares_outstanding=shares_outstanding,
        current_market_price=current_market_price,
        projection_years=projection_years,
        tv_method=tv_method,
        exit_ebitda_multiple=exit_ebitda_multiple,
        sector=raw.sector if raw else "",
        promoter_pledge_pct=raw.promoter_pledge_pct if raw else 0.0,
        is_cyclical=raw.sector.lower() in {"metals", "steel", "oil & gas"} if raw else False,
        is_nbfc_or_bank=raw.sector.lower() in {"banking", "nbfc", "private sector bank"} if raw else False,
    )
    st.session_state.dcf_inputs = dcf_inputs

    from dcf.engine.sensitivity import (
        build_sensitivity_table,
        get_default_sensitivity_ranges,
        run_scenarios,
    )
    from dcf.engine.valuation import run_dcf_valuation

    with st.spinner("Running DCF..."):
        try:
            result = run_dcf_valuation(dcf_inputs)
        except ValueError as e:
            st.error(f"Valuation error: {e}")
            st.stop()

        st.session_state.valuation_result = result
        st.session_state.warnings = result.warnings

        ranges = get_default_sensitivity_ranges(result.wacc, dcf_inputs.stable_growth_rate)
        if len(ranges["wacc"]) >= 2 and len(ranges["stable_growth_rate"]) >= 2:
            sensitivity_df = build_sensitivity_table(
                dcf_inputs,
                "wacc", ranges["wacc"],
                "stable_growth_rate", ranges["stable_growth_rate"],
            )
            st.session_state.sensitivity_df = sensitivity_df

        st.session_state.scenarios = run_scenarios(dcf_inputs)

    st.success("Valuation complete! Navigate to **Valuation Results** →")
