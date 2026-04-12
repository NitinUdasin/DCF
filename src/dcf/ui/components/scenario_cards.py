"""Bear / Base / Bull scenario card components."""

from __future__ import annotations

import streamlit as st


def render_scenario_cards(scenarios: list) -> None:
    """
    Renders three side-by-side cards for Bear, Base, Bull scenarios.
    Each card shows: IV/share, MoS, key changed inputs.
    """
    cols = st.columns(3)
    card_styles = {
        "Bear": {"emoji": "🐻", "color": "#d62728"},
        "Base": {"emoji": "⚖️", "color": "#1f77b4"},
        "Bull": {"emoji": "🐂", "color": "#2ca02c"},
    }

    for col, scenario in zip(cols, scenarios):
        name = scenario.name
        result = scenario.result
        inp = scenario.inputs
        style = card_styles.get(name, {"emoji": "", "color": "#888"})

        with col:
            iv = result.intrinsic_value_per_share
            mos = result.margin_of_safety
            mos_str = f"+{mos:.1%}" if mos >= 0 else f"{mos:.1%}"
            mos_color = "#2ca02c" if mos >= 0 else "#d62728"

            st.markdown(
                f"""
                <div style="border:2px solid {style['color']}; border-radius:10px;
                            padding:16px; text-align:center; height:240px;">
                  <h3 style="color:{style['color']}; margin:0;">
                    {style['emoji']} {name}
                  </h3>
                  <hr style="border-color:{style['color']}; margin:8px 0;">
                  <p style="font-size:1.8rem; font-weight:bold; margin:4px 0;">
                    ₹{iv:,.0f}
                  </p>
                  <p style="font-size:0.9rem; color:#666; margin:0;">Intrinsic Value/Share</p>
                  <p style="font-size:1.2rem; color:{mos_color}; margin:8px 0; font-weight:bold;">
                    MoS: {mos_str}
                  </p>
                  <p style="font-size:0.75rem; color:#888; margin:0;">
                    Growth: {inp.revenue_growth_rate:.1%} |
                    Margin: {inp.operating_margin:.1%} |
                    β: {inp.beta:.2f}
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
