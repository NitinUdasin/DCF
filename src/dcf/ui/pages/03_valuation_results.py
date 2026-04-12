"""
Page 3: Valuation Results
KPI row, EV→Equity waterfall, forecast table, value composition.
"""

import streamlit as st

from dcf.ui.components.forecast_table import render_forecast_table
from dcf.ui.components.risk_flags import render_sector_warnings
from dcf.ui.components.waterfall_chart import render_waterfall_chart
from dcf.ui.session_state import init_session_state

init_session_state()

st.title("Valuation Results")

result = st.session_state.valuation_result
if result is None:
    st.info("Run the DCF valuation on the **Assumptions** page first.")
    st.stop()

inputs = st.session_state.dcf_inputs

# ── Page help ─────────────────────────────────────────────────────────────────
with st.expander("How to read this page", expanded=False):
    st.markdown("""
**Step 3 of 5 — Inspect the valuation output.**

This page shows every component of the DCF calculation.

**Top KPI row:**

| Metric | Meaning |
|---|---|
| **Intrinsic Value / Share** | The DCF-derived fair value per equity share in ₹. Compare to the current market price. |
| **Market Price** | Current traded price you entered on the Assumptions page. |
| **Margin of Safety** | (IV − CMP) ÷ IV. Positive = stock appears undervalued by your assumptions. Negative = overvalued. A 20–30% positive MoS is often used as a buy threshold. |
| **WACC (Growth)** | Discount rate for the explicit forecast period, using the company's current beta. |
| **Stable WACC** | Discount rate for the terminal phase, where beta has mean-reverted to 1.0 (Damodaran). Typically lower than growth-phase WACC for high-beta stocks. |

**EV → Equity Waterfall:**
Shows how Enterprise Value is converted to Equity Value:
> Equity Value = Enterprise Value − Debt − Minority Interest + Cash

**Value Composition Pie:**
Shows what fraction of Enterprise Value comes from:
- **PV of FCFFs**: present value of explicitly projected free cash flows (years 1–10).
- **PV of Terminal Value**: present value of all cash flows beyond year 10.
If terminal value exceeds 70–80% of EV, your valuation is highly sensitive to the terminal growth rate assumption. Check the Sensitivity page.

**Forecast Table:**
Year-by-year projection of Revenue, EBIT, NOPAT, Reinvestment, and FCFF.
All monetary values are in ₹ Crores.

**Discounted FCFF by Year (expandable):**
Shows the present value of each year's FCFF after discounting at WACC.
Useful to see which forecast years contribute the most to value.
""")

# ── Warnings ──────────────────────────────────────────────────────────────────
if result.warnings:
    render_sector_warnings(result.warnings)

# ── KPI Row ───────────────────────────────────────────────────────────────────
k1, k2, k3, k4, k5 = st.columns(5)
iv = result.intrinsic_value_per_share
cmp = result.current_market_price
mos = result.margin_of_safety

k1.metric(
    "Intrinsic Value / Share", f"₹{iv:,.2f}",
    help="DCF-derived fair value per share. Formula: Equity Value ÷ Shares Outstanding.",
)
k2.metric(
    "Market Price", f"₹{cmp:,.2f}",
    help="Current market price entered on the Assumptions page.",
)
k3.metric(
    "Margin of Safety",
    f"{mos:.1%}",
    delta="Undervalued" if mos > 0 else "Overvalued",
    delta_color="normal" if mos > 0 else "inverse",
    help="(Intrinsic Value − Market Price) ÷ Intrinsic Value. Positive = margin of safety exists.",
)
k4.metric(
    "WACC (Growth)", f"{result.wacc:.2%}",
    help="Discount rate for explicit forecast period. Uses the company's current beta.",
)
k5.metric(
    "Stable WACC", f"{result.stable_wacc:.2%}",
    help="Terminal-phase discount rate. Beta mean-reverts to 1.0 (Damodaran). Used to discount terminal value.",
)

st.divider()

# ── EV Bridge Waterfall ───────────────────────────────────────────────────────
col_chart, col_summary = st.columns([3, 2])

with col_chart:
    render_waterfall_chart(
        enterprise_value=result.enterprise_value,
        minus_debt=result.minus_debt,
        minus_minority_interest=result.minus_minority_interest,
        plus_cash=result.plus_cash,
        equity_value=result.equity_value,
    )

with col_summary:
    st.subheader("Value Summary")
    rows = [
        ("Enterprise Value", f"₹{result.enterprise_value:,.0f} Cr"),
        ("Less: Debt", f"₹{result.minus_debt:,.0f} Cr"),
        ("Less: Minority Interest", f"₹{result.minus_minority_interest:,.0f} Cr"),
        ("Add: Cash & Equivalents", f"₹{result.plus_cash:,.0f} Cr"),
        ("**Equity Value**", f"**₹{result.equity_value:,.0f} Cr**"),
        ("Shares Outstanding", f"{inputs.shares_outstanding:.2f} Cr"),
        ("**IV / Share**", f"**₹{iv:,.2f}**"),
        ("PV of FCFFs", f"₹{result.pv_fcff_sum:,.0f} Cr ({(1 - result.tv_as_pct_of_ev):.0%})"),
        ("PV of Terminal Value", f"₹{result.pv_terminal_value:,.0f} Cr ({result.tv_as_pct_of_ev:.0%})"),
        ("Cost of Equity", f"{result.cost_of_equity:.2%}"),
    ]
    for label, value in rows:
        c1, c2 = st.columns([3, 2])
        c1.markdown(label)
        c2.markdown(value)

    st.caption(result.tv_description)

st.divider()

# ── Value Composition Pie ─────────────────────────────────────────────────────
import plotly.graph_objects as go

fig_pie = go.Figure(go.Pie(
    labels=["PV of FCFFs (Growth Period)", "PV of Terminal Value"],
    values=[result.pv_fcff_sum, result.pv_terminal_value],
    hole=0.4,
    marker_colors=["#1f77b4", "#ff7f0e"],
    texttemplate="%{label}<br>₹%{value:,.0f} Cr<br>(%{percent})",
))
fig_pie.update_layout(
    title="Enterprise Value Composition",
    showlegend=False,
    height=320,
    margin=dict(t=50, b=20, l=20, r=20),
)
st.plotly_chart(fig_pie, use_container_width=True)

st.divider()

# ── Forecast Table ────────────────────────────────────────────────────────────
st.subheader("Detailed Forecast Table")
st.caption(
    "Year-by-year projection: Revenue, EBIT, NOPAT, Reinvestment, and FCFF. "
    "All values in ₹ Crores. Growth rate decays linearly from Year-1 rate toward the stable rate."
)
render_forecast_table(result.projection_df)

# ── Discounted FCFF per year ──────────────────────────────────────────────────
with st.expander("Discounted FCFF by Year"):
    st.caption(
        "Present value of each year's FCFF after discounting at the growth-phase WACC. "
        "PV = FCFF ÷ (1 + WACC)^year"
    )
    df_pv = result.projection_df[["FY_Label", "FCFF"]].copy()
    df_pv["PV_FCFF"] = result.pv_fcff_list
    df_pv.columns = ["FY", "FCFF (₹ Cr)", "PV of FCFF (₹ Cr)"]
    st.dataframe(df_pv.set_index("FY"), use_container_width=True)
