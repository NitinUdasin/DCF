"""Risk warning banner components for Indian market-specific flags."""

from __future__ import annotations

import streamlit as st


def render_sector_warnings(warnings: list[str]) -> None:
    """
    Renders warning and error banners from validator output.
    [ERROR] messages → st.error()
    [WARNING] messages → st.warning()
    """
    for w in warnings:
        if w.startswith("[ERROR]"):
            st.error(w.replace("[ERROR] ", ""))
        elif w.startswith("[WARNING]"):
            st.warning(w.replace("[WARNING] ", ""))
        else:
            st.info(w)


def render_nbfc_flag(company_name: str) -> None:
    st.warning(
        f"**{company_name}** appears to be a bank or NBFC. "
        "DCF is not appropriate for financial institutions due to opaque capital structure. "
        "Consider Dividend Discount Model (DDM) or Excess Return Model instead."
    )


def render_cyclical_flag(company_name: str) -> None:
    st.warning(
        f"**{company_name}** is in a cyclical sector. "
        "Using last-year FCFF may overstate/understate intrinsic value. "
        "Recommended: use 5–7 year average FCFF in the valuation inputs."
    )


def render_pledge_flag(company_name: str, pledge_pct: float) -> None:
    st.warning(
        f"**{company_name}** has high promoter pledge ({pledge_pct:.1%} > 30%). "
        "Pledged shares can be force-sold if the stock price falls, "
        "creating additional downside risk. Factor this into your margin of safety."
    )


def render_graceful_degradation_banner(missing_keys: list[str]) -> None:
    """Shown when AI features are unavailable due to missing API keys."""
    keys_str = ", ".join(f"`{k}`" for k in missing_keys)
    st.info(
        f"AI features are in manual mode. {keys_str} not found in environment. "
        "You can still run a full DCF valuation by entering inputs manually. "
        "Set API keys in `.env` to enable AI input suggestions and commentary."
    )
