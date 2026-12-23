"""
Streamlit session state schema and helpers.
All computation results live here — pages only read, never call engine directly.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

if TYPE_CHECKING:
    from dcf.data.run_store import SavedRun


# ── Session state keys ────────────────────────────────────────────────────────
_KEYS = [
    "ticker", "raw_data", "agent_suggestions", "agent_rationale",
    "dcf_inputs", "valuation_result", "sensitivity_df",
    "scenarios", "commentary", "warnings",
    "fetch_in_progress", "valuation_in_progress",
    "india_defaults", "current_run_id", "loaded_inputs",
    "bull_arguments", "bear_arguments",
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
        "current_run_id": None,    # saved run that valuation_result belongs to
        "loaded_inputs": None,     # inputs of a loaded run: starting values on Assumptions
        "bull_arguments": [],
        "bear_arguments": [],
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
    st.session_state.bull_arguments = []
    st.session_state.bear_arguments = []
    st.session_state.current_run_id = None


def restore_run(run: SavedRun) -> None:
    """Puts a saved run into the session, as if it had just been calculated."""
    state = st.session_state
    state.ticker = run.inputs.ticker
    state.raw_data = run.raw_data
    state.agent_suggestions = {}
    state.agent_rationale = run.rationale
    state.loaded_inputs = run.inputs
    state.dcf_inputs = run.inputs
    state.valuation_result = run.result
    state.scenarios = run.scenarios
    state.sensitivity_df = run.sensitivity_df
    state.warnings = run.result.warnings
    state.commentary = run.commentary
    state.bull_arguments = run.bull_arguments
    state.bear_arguments = run.bear_arguments
    state.current_run_id = run.run_id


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
