"""
Streamlit session state schema and helpers.
All computation results live here — pages only read, never call engine directly.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

if TYPE_CHECKING:
    pass


# ── Session state keys ────────────────────────────────────────────────────────
_KEYS = [
    "ticker", "raw_data", "agent_suggestions", "agent_rationale",
    "dcf_inputs", "valuation_result", "sensitivity_df",
    "scenarios", "commentary", "warnings",
    "fetch_in_progress", "valuation_in_progress",
    "india_defaults",
]


def init_session_state() -> None:
    """Initializes all session state keys with defaults if not already set."""
    defaults = {
        "ticker": "",
        "raw_data": None,
        "agent_suggestions": {},
        "agent_rationale": {},
        "dcf_inputs": None,
        "valuation_result": None,
        "sensitivity_df": None,
        "scenarios": None,
        "commentary": "",
        "warnings": [],
        "fetch_in_progress": False,
        "valuation_in_progress": False,
        "india_defaults": None,
    }
    for key, default in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default


def reset_valuation() -> None:
    """Clears valuation results when inputs change."""
    st.session_state.valuation_result = None
    st.session_state.sensitivity_df = None
    st.session_state.scenarios = None
    st.session_state.commentary = ""


def reset_all() -> None:
    """Full reset — clears all session state."""
    for key in _KEYS:
        if key in st.session_state:
            del st.session_state[key]
    init_session_state()


def get_india_defaults() -> dict:
    """Returns India market defaults, fetching live G-Sec if not cached in session."""
    if st.session_state.get("india_defaults") is None:
        from dcf.data.rbi_client import get_india_market_defaults
        st.session_state.india_defaults = get_india_market_defaults()
    return st.session_state.india_defaults
