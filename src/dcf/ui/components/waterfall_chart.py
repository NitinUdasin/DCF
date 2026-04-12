"""Plotly waterfall chart: EV → Equity Value bridge."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st


def render_waterfall_chart(
    enterprise_value: float,
    minus_debt: float,
    minus_minority_interest: float,
    plus_cash: float,
    equity_value: float,
) -> None:
    """
    Renders an EV → Equity Value waterfall chart.
    All values in ₹ Crores.
    """
    labels = ["Enterprise Value", "Less: Debt", "Less: Minority Interest", "Add: Cash", "Equity Value"]
    values = [enterprise_value, -minus_debt, -minus_minority_interest, plus_cash, equity_value]
    measures = ["absolute", "relative", "relative", "relative", "total"]

    # Drop zero-value intermediates for cleaner chart
    filtered = [(l, v, m) for l, v, m in zip(labels, values, measures) if v != 0 or m == "absolute"]
    labels_f = [x[0] for x in filtered]
    values_f = [x[1] for x in filtered]
    measures_f = [x[2] for x in filtered]

    fig = go.Figure(go.Waterfall(
        name="EV Bridge",
        orientation="v",
        measure=measures_f,
        x=labels_f,
        y=values_f,
        texttemplate="₹%{y:,.0f} Cr",
        textposition="outside",
        connector={"line": {"color": "rgb(63, 63, 63)"}},
        increasing={"marker": {"color": "#2ca02c"}},
        decreasing={"marker": {"color": "#d62728"}},
        totals={"marker": {"color": "#1f77b4"}},
    ))

    fig.update_layout(
        title="Enterprise Value → Equity Value Bridge",
        yaxis_title="₹ Crores",
        showlegend=False,
        height=420,
        margin=dict(t=60, b=40, l=60, r=20),
    )

    st.plotly_chart(fig, use_container_width=True)
