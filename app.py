"""
DCF Investment Calculator — Streamlit App Entry Point

Damodaran-Style DCF Valuation for Indian Stocks (NSE/BSE).
Run with: uv run streamlit run app.py
"""

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="DCF Calculator — India",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Page definitions ──────────────────────────────────────────────────────────
# st.navigation() explicitly registers pages from any path in the project.
pages = st.navigation(
    [
        st.Page("src/dcf/ui/pages/01_ticker_input.py",      title="Ticker Input",        icon="🔍"),
        st.Page("src/dcf/ui/pages/02_assumptions.py",        title="Assumptions",         icon="⚙️"),
        st.Page("src/dcf/ui/pages/03_valuation_results.py", title="Valuation Results",   icon="📊"),
        st.Page("src/dcf/ui/pages/04_sensitivity.py",        title="Sensitivity",         icon="🎯"),
        st.Page("src/dcf/ui/pages/05_ai_commentary.py",     title="AI Commentary",       icon="🤖"),
        st.Page("src/dcf/ui/pages/06_saved_runs.py",         title="Saved Runs",          icon="📁"),
    ],
    position="sidebar",
)

# ── Sidebar extras (shown on all pages) ───────────────────────────────────────
with st.sidebar:
    st.divider()

    from dcf.ui.session_state import get_india_defaults, init_session_state
    init_session_state()

    raw = st.session_state.get("raw_data")
    if raw:
        st.markdown(f"**Ticker:** {st.session_state.ticker}")
        st.markdown(f"**Company:** {raw.company_name}")
        st.markdown(f"**Sector:** {raw.sector or 'Unknown'}")
        st.markdown(f"**FY:** {raw.financial_year}")
        st.markdown(f"**Data:** {', '.join(raw.data_sources) or 'manual'}")
        st.divider()

    st.subheader("Market Defaults")
    try:
        defaults = get_india_defaults()
        st.metric("10-yr G-Sec Yield", f"{defaults['risk_free_rate']:.2%}")
        if defaults["risk_free_as_of"]:
            st.caption(f"{defaults['risk_free_source']}, {defaults['risk_free_as_of']}")
        else:
            st.warning("Fixed default: today's G-Sec yield could not be fetched from RBI.")
        st.metric("India ERP (Damodaran)", f"{defaults['erp']:.2%}")
        st.metric(
            "Terminal Growth Range",
            f"{defaults['terminal_growth_lo']:.0%}–{defaults['terminal_growth_hi']:.0%}",
        )
    except Exception:
        st.caption("Market data unavailable.")

    st.divider()
    st.caption("Built with Python · Streamlit · Claude")

# ── Run the selected page ─────────────────────────────────────────────────────
pages.run()
