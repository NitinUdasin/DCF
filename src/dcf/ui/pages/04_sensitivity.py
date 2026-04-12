"""
Page 4: Sensitivity Analysis & Scenarios
Two-variable heatmap, Bear/Base/Bull scenario cards, tornado chart.
"""

import streamlit as st

from dcf.engine.sensitivity import build_sensitivity_table, get_default_sensitivity_ranges
from dcf.ui.components.scenario_cards import render_scenario_cards
from dcf.ui.components.sensitivity_heatmap import render_sensitivity_heatmap
from dcf.ui.session_state import init_session_state

init_session_state()

st.title("Sensitivity & Scenario Analysis")

result = st.session_state.valuation_result
scenarios = st.session_state.scenarios
inputs = st.session_state.dcf_inputs

if result is None or inputs is None:
    st.info("Run the DCF valuation on the **Assumptions** page first.")
    st.stop()

# ── Page help ─────────────────────────────────────────────────────────────────
with st.expander("How to use this page", expanded=False):
    st.markdown("""
**Step 4 of 5 — Stress-test your valuation assumptions.**

A DCF is only as good as its assumptions. This page helps you understand
how sensitive the intrinsic value is to changes in key inputs.

---

**Bear / Base / Bull Scenario Cards**

Three pre-built scenarios automatically stress-test the base case:

| Scenario | Revenue Growth | Operating Margin | Beta |
|---|---|---|---|
| **Bear** | Base × 0.7 | Base × 0.9 | Base × 1.2 |
| **Base** | As entered | As entered | As entered |
| **Bull** | Base × 1.3 | Base × 1.1 | Base × 0.9 |

---

**Two-Variable Sensitivity Heatmap**

Shows how intrinsic value changes across a grid of two variables simultaneously.
- Green cells = higher intrinsic value (better upside).
- Red cells = lower intrinsic value (downside risk).
- The diagonal from top-right to bottom-left typically represents valuation break-even vs current market price.

**Variables you can vary:**

| Variable | What it measures |
|---|---|
| **WACC** | Discount rate — adjusted by back-solving beta from the target WACC |
| **Terminal Growth Rate** | Perpetual growth assumption after forecast period |
| **Operating Margin** | EBIT as % of revenue |
| **Revenue Growth (Year 1)** | Initial growth rate (decays linearly to stable) |
| **Beta** | Systematic risk vs Nifty 50 |

**Steps (rows):** number of evenly-spaced values across the slider range. More steps = finer grid, slower computation.

---

**Tornado Chart — IV/Share Sensitivity (±10% perturbation)**

Ranks variables by their impact on intrinsic value.
- The longest bar = the assumption your valuation is most sensitive to.
- Red bar = IV when variable is 10% lower than base.
- Green bar = IV when variable is 10% higher than base.
- The vertical dashed line = base-case IV.

Use the tornado to focus your due diligence on the most impactful assumptions.
""")

# ── Scenario Cards ────────────────────────────────────────────────────────────
st.subheader("Bear / Base / Bull Scenarios")
if scenarios:
    render_scenario_cards(scenarios)
else:
    st.warning("No scenario data available.")

st.divider()

# ── Sensitivity Heatmap ───────────────────────────────────────────────────────
st.subheader("Two-Variable Sensitivity Analysis")

var_options = {
    "WACC": "wacc",
    "Terminal Growth Rate": "stable_growth_rate",
    "Operating Margin": "operating_margin",
    "Revenue Growth (Year 1)": "revenue_growth_rate",
    "Beta": "beta",
}

col1, col2, col3 = st.columns(3)
with col1:
    var1_label = st.selectbox(
        "Variable 1 (rows)",
        list(var_options.keys()),
        index=0,
        help="The variable that changes along the rows of the heatmap table.",
    )
with col2:
    var2_label = st.selectbox(
        "Variable 2 (columns)",
        list(var_options.keys()),
        index=1,
        help="The variable that changes across the columns of the heatmap table.",
    )
with col3:
    metric_label = st.selectbox(
        "Output Metric",
        ["Intrinsic Value / Share", "Margin of Safety"],
        help=(
            "**Intrinsic Value / Share**: shows ₹ per share in each cell. "
            "**Margin of Safety**: shows (IV − CMP) ÷ IV — positive values indicate undervaluation."
        ),
    )

var1_name = var_options[var1_label]
var2_name = var_options[var2_label]
metric_key = "intrinsic_value_per_share" if "Intrinsic" in metric_label else "margin_of_safety"

if var1_name == var2_name:
    st.warning("Please select two different variables.")
    st.stop()

# Default ranges
defaults = get_default_sensitivity_ranges(result.wacc, inputs.stable_growth_rate)

def _default_range(var_name: str) -> tuple[float, float, float]:
    """Returns (min, max, default_value) for slider."""
    current_val = getattr(inputs, var_name, None)
    if current_val is None and var_name == "wacc":
        current_val = result.wacc
    if current_val is None:
        current_val = 0.10
    return max(0.0, current_val - 0.05), min(current_val + 0.1, 0.99), current_val

min1, max1, def1 = _default_range(var1_name)
min2, max2, def2 = _default_range(var2_name)

col_r1, col_r2 = st.columns(2)
with col_r1:
    v1_range = st.slider(
        f"{var1_label} range",
        min_value=round(min1, 3), max_value=round(max1, 3),
        value=(round(min1, 3), round(max1, 3)),
        step=0.005,
        format="%.3f",
        help=(
            f"Set the minimum and maximum values for **{var1_label}** to sweep across. "
            "The range is divided into the number of steps you choose below."
        ),
    )
with col_r2:
    v2_range = st.slider(
        f"{var2_label} range",
        min_value=round(min2, 3), max_value=round(max2, 3),
        value=(round(min2, 3), round(max2, 3)),
        step=0.005,
        format="%.3f",
        help=(
            f"Set the minimum and maximum values for **{var2_label}** to sweep across. "
            "The range is divided into the number of steps you choose below."
        ),
    )

steps = st.select_slider(
    "Steps per variable",
    [3, 4, 5, 6, 7],
    value=5,
    help=(
        "Number of evenly-spaced values to test for each variable. "
        "Total DCF runs = Steps × Steps. "
        "5 steps = 25 runs (fast). 7 steps = 49 runs (slower but finer grid)."
    ),
)

import numpy as np

v1_values = np.linspace(v1_range[0], v1_range[1], steps).round(4).tolist()
v2_values = np.linspace(v2_range[0], v2_range[1], steps).round(4).tolist()

if st.button("Compute Sensitivity Table", type="primary"):
    with st.spinner("Running sensitivity analysis..."):
        sensitivity_df = build_sensitivity_table(
            inputs,
            var1_name, v1_values,
            var2_name, v2_values,
            output_metric=metric_key,
        )
        st.session_state.sensitivity_df = sensitivity_df
        render_sensitivity_heatmap(
            sensitivity_df,
            var1_label, var2_label,
            metric_label=metric_label,
            current_market_price=result.current_market_price,
        )
elif st.session_state.sensitivity_df is not None:
    render_sensitivity_heatmap(
        st.session_state.sensitivity_df,
        var1_label, var2_label,
        metric_label=metric_label,
        current_market_price=result.current_market_price,
    )

st.divider()

# ── Tornado Chart ─────────────────────────────────────────────────────────────
st.subheader("Sensitivity Tornado — Impact on IV/Share")
st.caption(
    "Each bar shows the range of IV/share when a variable is perturbed ±10% from its base value. "
    "Variables are ranked from most impactful (top) to least impactful (bottom)."
)

import plotly.graph_objects as go

base_iv = result.intrinsic_value_per_share
perturbation = 0.10   # ±10% perturbation on each variable

tornado_data = []
for label, var_name in var_options.items():
    try:
        curr_val = getattr(inputs, var_name) if hasattr(inputs, var_name) else result.wacc
        if curr_val is None or curr_val == 0:
            continue
        delta = curr_val * perturbation

        from dcf.engine.sensitivity import _override_inputs
        from dcf.engine.valuation import run_dcf_valuation

        hi = run_dcf_valuation(_override_inputs(inputs, {var_name: curr_val + delta}))
        lo = run_dcf_valuation(_override_inputs(inputs, {var_name: max(0.001, curr_val - delta)}))
        swing = hi.intrinsic_value_per_share - lo.intrinsic_value_per_share
        tornado_data.append({
            "Variable": label,
            "Low IV": lo.intrinsic_value_per_share,
            "High IV": hi.intrinsic_value_per_share,
            "Swing": abs(swing),
        })
    except Exception:
        continue

if tornado_data:
    tornado_data.sort(key=lambda x: x["Swing"], reverse=True)
    fig_t = go.Figure()
    for item in tornado_data:
        lo_val = min(item["Low IV"], item["High IV"])
        hi_val = max(item["Low IV"], item["High IV"])
        fig_t.add_trace(go.Bar(
            y=[item["Variable"]],
            x=[lo_val - base_iv],
            base=base_iv,
            orientation="h",
            marker_color="#d62728",
            showlegend=False,
            name="Low",
        ))
        fig_t.add_trace(go.Bar(
            y=[item["Variable"]],
            x=[hi_val - base_iv],
            base=base_iv,
            orientation="h",
            marker_color="#2ca02c",
            showlegend=False,
            name="High",
        ))

    fig_t.update_layout(
        title="Tornado Chart — IV/Share Sensitivity (±10% perturbation)",
        xaxis_title="Intrinsic Value / Share (₹)",
        barmode="overlay",
        height=350,
        margin=dict(t=50, b=40, l=160, r=20),
    )
    fig_t.add_vline(x=base_iv, line_dash="dash", line_color="black",
                    annotation_text=f"Base: ₹{base_iv:,.0f}")
    st.plotly_chart(fig_t, use_container_width=True)
