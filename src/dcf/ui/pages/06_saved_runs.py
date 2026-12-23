"""
Page 6: Saved Runs
Lists every saved valuation, restores one into the other pages, or deletes it.
"""

import pandas as pd
import streamlit as st

from dcf.data.run_store import RunStoreError, delete_run, list_runs, load_run
from dcf.ui.session_state import init_session_state, restore_run

init_session_state()

st.title("Saved Runs")
st.caption(
    "Every valuation is saved automatically when you click **Run DCF Valuation**. "
    "Load one to see its results again or to continue from its assumptions."
)

deleted = st.session_state.pop("deleted_run_label", None)
if deleted:
    st.success(f"Deleted: {deleted}")

runs = list_runs()
if not runs:
    st.info("No saved runs yet. Run a valuation on the **Assumptions** page first.")
    st.stop()

open_id = st.session_state.current_run_id
open_run = next((r for r in runs if r["run_id"] == open_id), None)
if open_run:
    st.success(
        f"Open run: **{open_run['company_name']}**, {open_run['saved_at']:%d %b %Y %H:%M}. "
        "See **Valuation Results**, **Sensitivity** and **AI Commentary**, or change its inputs "
        "on **Assumptions**. Running it again saves a new run."
    )

tickers = sorted({r["ticker"] for r in runs})
ticker = st.selectbox("Company", ["All", *tickers])
shown = [r for r in runs if ticker in ("All", r["ticker"])]

table = pd.DataFrame([
    {
        "Saved": f"{r['saved_at']:%d %b %Y %H:%M}",
        "Ticker": r["ticker"],
        "Company": r["company_name"],
        "FY": r["financial_year"],
        "IV / Share": f"₹{r['intrinsic_value']:,.2f}",
        "Market Price": f"₹{r['market_price']:,.2f}",
        "Margin of Safety": f"{r['margin_of_safety']:.1%}",
        "WACC": f"{r['wacc']:.2%}",
        "Growth (Yr 1)": f"{r['revenue_growth']:.1%}",
        "EBIT Margin": f"{r['operating_margin']:.1%}",
        "AI Commentary": "Yes" if r["has_commentary"] else "No",
    }
    for r in shown
])
st.dataframe(table, use_container_width=True, hide_index=True)

# The id makes every label unique: the selection, and so Delete, must never be ambiguous
labels = {
    r["run_id"]: (
        f"{r['saved_at']:%d %b %Y %H:%M:%S} | {r['ticker']} | IV ₹{r['intrinsic_value']:,.2f} "
        f"| #{r['run_id'][-4:]}"
    )
    for r in shown
}
run_id = st.selectbox("Run to load or delete", list(labels), format_func=labels.get)

load_col, delete_col, _ = st.columns([1, 1, 4])
load_clicked = load_col.button("Load Run", type="primary", use_container_width=True)
if delete_col.button("Delete Run", use_container_width=True):
    st.session_state.run_to_delete = run_id

if load_clicked:
    st.session_state.pop("run_to_delete", None)
    try:
        restore_run(load_run(run_id))
    except RunStoreError as e:
        st.error(str(e))
    else:
        st.rerun()   # so the sidebar shows the loaded company too

# Asks first, and only while the same run is still selected
if st.session_state.get("run_to_delete") == run_id:
    st.warning(f"Delete this run for good? It can't be restored.\n\n{labels[run_id]}")
    yes_col, no_col, _ = st.columns([1, 1, 4])
    if yes_col.button("Yes, delete it", type="primary", use_container_width=True):
        try:
            delete_run(run_id)
        except RunStoreError as e:
            st.error(str(e))
        else:
            if open_id == run_id:
                # Its results stay on screen, but are no longer a saved run
                st.session_state.current_run_id = None
            st.session_state.deleted_run_label = labels[run_id]
            del st.session_state.run_to_delete
            st.rerun()
    if no_col.button("Cancel", use_container_width=True):
        del st.session_state.run_to_delete
        st.rerun()
else:
    st.session_state.pop("run_to_delete", None)
