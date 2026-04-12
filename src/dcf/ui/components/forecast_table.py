"""Styled forecast table component."""

from __future__ import annotations

import pandas as pd
import streamlit as st


def render_forecast_table(projection_df: pd.DataFrame) -> None:
    """
    Renders the FCFF projection table with formatting:
    - Monetary columns formatted as ₹ Cr (2 dp)
    - Growth Rate and Margin formatted as %
    - Alternating row styling via pandas Styler
    """
    display = projection_df.copy()

    # Format columns
    pct_cols = ["Growth_Rate", "EBIT_Margin"]
    cr_cols = ["Revenue", "EBIT", "NOPAT", "Reinvestment", "FCFF"]

    for col in pct_cols:
        if col in display.columns:
            display[col] = display[col].map(lambda x: f"{x:.1%}")

    for col in cr_cols:
        if col in display.columns:
            display[col] = display[col].map(lambda x: f"₹{x:,.0f}")

    # Drop internal Year column if present, use FY_Label as index
    if "FY_Label" in display.columns:
        display = display.set_index("FY_Label")
        display.index.name = "FY"
    if "Year" in display.columns:
        display = display.drop(columns=["Year"])

    st.dataframe(
        display,
        use_container_width=True,
        hide_index=False,
    )
