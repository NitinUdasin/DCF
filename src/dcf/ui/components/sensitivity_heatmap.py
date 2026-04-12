"""Plotly sensitivity heatmap component."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


def render_sensitivity_heatmap(
    sensitivity_df: pd.DataFrame,
    var1_name: str,
    var2_name: str,
    metric_label: str = "Intrinsic Value (₹/share)",
    current_market_price: float = 0.0,
) -> None:
    """
    Renders a colour-coded heatmap of sensitivity analysis results.

    Green cells = large margin of safety (IV >> CMP).
    Red cells = overvalued (IV < CMP).
    """
    z_values = sensitivity_df.values.tolist()
    x_labels = [f"{v:.1%}" if v < 1 else f"{v:.1f}x" for v in sensitivity_df.columns.tolist()]
    y_labels = [f"{v:.1%}" if v < 1 else f"{v:.1f}x" for v in sensitivity_df.index.tolist()]

    # Build text annotations
    text_vals = [
        [f"₹{cell:,.0f}" if not pd.isna(cell) else "—" for cell in row]
        for row in z_values
    ]

    # Colour scale: red (below CMP) → white → green (above CMP)
    colorscale = [
        [0.0, "#d62728"],
        [0.5, "#ffffff"],
        [1.0, "#2ca02c"],
    ]
    zmid = current_market_price if current_market_price > 0 else None

    fig = go.Figure(go.Heatmap(
        z=z_values,
        x=x_labels,
        y=y_labels,
        text=text_vals,
        texttemplate="%{text}",
        colorscale=colorscale,
        zmid=zmid,
        colorbar=dict(title=metric_label),
        hoverongaps=False,
    ))

    fig.update_layout(
        title=f"Sensitivity: {var1_name} × {var2_name}",
        xaxis_title=var2_name,
        yaxis_title=var1_name,
        height=400,
        margin=dict(t=60, b=60, l=100, r=20),
    )

    st.plotly_chart(fig, use_container_width=True)
