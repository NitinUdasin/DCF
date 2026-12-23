"""Tests for dcf.data.run_store and the pages that use it."""

import dataclasses
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dcf.data import run_store
from dcf.data.data_models import RawFinancialData
from dcf.data.run_store import RunStoreError, SavedRun
from dcf.engine.sensitivity import build_sensitivity_table, run_scenarios
from dcf.engine.valuation import run_dcf_valuation
from dcf.inputs.input_schema import DCFInputs, ReinvestmentMethod, TerminalValueMethod

_PAGES = Path(__file__).resolve().parents[1] / "src" / "dcf" / "ui" / "pages"


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNS_FOLDER_PATH", str(tmp_path / "runs"))
    return tmp_path / "runs"


@pytest.fixture
def inputs():
    """Every choice differs from the Assumptions page's defaults."""
    return DCFInputs(
        ticker="M&M", company_name="Mahindra", financial_year="FY26",
        current_revenue=1000.0, revenue_growth_rate=0.123, stable_growth_rate=0.055,
        operating_margin=0.142, tax_rate=0.21,
        reinvestment_method=ReinvestmentMethod.REINVESTMENT_RATE, reinvestment_rate=0.45,
        market_value_equity=5000.0, market_value_debt=700.0, cost_of_debt=0.0925,
        cash_and_equivalents=120.0, minority_interest=30.0,
        risk_free_rate=0.0665, equity_risk_premium=0.0775, beta=1.15,
        shares_outstanding=12.5, current_market_price=400.0, projection_years=5,
        tv_method=TerminalValueMethod.EXIT_MULTIPLE, exit_ebitda_multiple=14.5,
        sector="Consumer Cyclical - Auto Manufacturers",
    )


@pytest.fixture
def run(inputs):
    table = build_sensitivity_table(
        inputs, "wacc", [0.05, 0.12], "stable_growth_rate", [0.05, 0.06]
    )
    table.iloc[0, 1] = float("nan")
    return SavedRun(
        inputs=inputs, result=run_dcf_valuation(inputs), scenarios=run_scenarios(inputs),
        sensitivity_df=table, raw_data=RawFinancialData(ticker="M&M", company_name="Mahindra"),
        rationale={"revenue_growth_rate": "₹ reason"},
    )


def _assert_same_result(actual, expected):
    pd.testing.assert_frame_equal(actual.projection_df, expected.projection_df)
    for f in dataclasses.fields(expected):
        if f.name != "projection_df":
            assert getattr(actual, f.name) == getattr(expected, f.name), f.name


def test_round_trip(run):
    loaded = run_store.load_run(run_store.save_run(run))
    assert loaded.inputs == run.inputs
    assert loaded.raw_data == run.raw_data
    assert loaded.rationale == run.rationale
    _assert_same_result(loaded.result, run.result)
    pd.testing.assert_frame_equal(loaded.sensitivity_df, run.sensitivity_df)
    assert [s.name for s in loaded.scenarios] == ["Bear", "Base", "Bull"]
    for actual, expected in zip(loaded.scenarios, run.scenarios, strict=True):
        assert actual.inputs == expected.inputs
        _assert_same_result(actual.result, expected.result)


def test_same_inputs_make_separate_runs(run):
    assert run_store.save_run(run) != run_store.save_run(run)
    assert len(run_store.list_runs()) == 2


def test_commentary_is_added_to_the_run(run):
    run_id = run_store.save_run(run)
    run_store.add_commentary(run_id, "Text", ["up"], ["down"])
    loaded = run_store.load_run(run_id)
    assert (loaded.commentary, loaded.bull_arguments, loaded.bear_arguments) == (
        "Text", ["up"], ["down"],
    )
    assert loaded.inputs == run.inputs


def test_damaged_files_do_not_hide_good_runs(run, runs_dir):
    run_id = run_store.save_run(run)
    (runs_dir / "broken.json").write_text("{", encoding="utf-8")
    (runs_dir / "other.json").write_text('{"inputs": {}}', encoding="utf-8")
    assert [r["run_id"] for r in run_store.list_runs()] == [run_id]
    for bad in ("broken", "other", "missing"):
        with pytest.raises(RunStoreError):
            run_store.load_run(bad)


def test_unwritable_folder_is_reported(run, runs_dir):
    runs_dir.write_text("a file, not a folder", encoding="utf-8")
    with pytest.raises(RunStoreError, match="could not be saved"):
        run_store.save_run(run)


# ── Pages ─────────────────────────────────────────────────────────────────────

_DEFAULTS = {
    "risk_free_rate": 0.07, "risk_free_source": "RBI", "risk_free_as_of": "2026-12-22",
    "erp": 0.08, "terminal_growth_lo": 0.05, "terminal_growth_hi": 0.07,
}


def _page(name, **state):
    page = AppTest.from_file(str(_PAGES / name), default_timeout=30)
    page.session_state["india_defaults"] = _DEFAULTS
    for key, value in state.items():
        page.session_state[key] = value
    return page.run()


def _click(page, label):
    return next(b for b in page.button if label in b.label).click().run()


def test_empty_page():
    page = _page("06_saved_runs.py")
    assert not page.exception
    assert "No saved runs" in page.info[0].value


def test_loaded_run_can_be_rerun_with_the_same_inputs_and_result(run):
    run_id = run_store.save_run(run)
    page = _click(_page("06_saved_runs.py"), "Load Run")
    assert not page.exception
    assert page.session_state["current_run_id"] == run_id

    restored = {
        k: page.session_state[k]
        for k in ("ticker", "raw_data", "agent_suggestions", "agent_rationale", "loaded_inputs")
    }
    page = _click(_page("02_assumptions.py", **restored), "Run DCF")
    assert not page.exception
    rerun = page.session_state["dcf_inputs"]
    for f in dataclasses.fields(DCFInputs):
        if f.name in ("sector", "is_cyclical", "is_nbfc_or_bank", "financial_year"):
            continue   # taken from raw_data
        expected = getattr(run.inputs, f.name)
        if isinstance(expected, float):
            expected = pytest.approx(expected)
        assert getattr(rerun, f.name) == expected, f.name
    assert page.session_state["valuation_result"].intrinsic_value_per_share == pytest.approx(
        run.result.intrinsic_value_per_share
    )
    assert len(run_store.list_runs()) == 2
    assert page.session_state["current_run_id"] != run_id


@pytest.mark.parametrize(
    "name", ["03_valuation_results.py", "04_sensitivity.py", "05_ai_commentary.py"]
)
def test_result_pages_show_a_loaded_run(run, name):
    run_id = run_store.save_run(run)
    run_store.add_commentary(run_id, "Saved commentary", ["up"], ["down"])
    loaded = run_store.load_run(run_id)
    page = _page(
        name, ticker="M&M", dcf_inputs=loaded.inputs, valuation_result=loaded.result,
        scenarios=loaded.scenarios, sensitivity_df=loaded.sensitivity_df,
        raw_data=loaded.raw_data, commentary=loaded.commentary,
        bull_arguments=loaded.bull_arguments, bear_arguments=loaded.bear_arguments,
    )
    assert not page.exception
    if name.startswith("05"):
        assert any("Saved commentary" in m.value for m in page.markdown)


def test_new_commentary_is_saved_with_the_run(run, mocker, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    mocker.patch("dcf.agent.graph.run_commentary", return_value={
        "commentary_markdown": "Fresh", "bull_arguments": ["b"], "bear_arguments": [],
    })
    run_id = run_store.save_run(run)
    page = _page(
        "05_ai_commentary.py", ticker="M&M", dcf_inputs=run.inputs, valuation_result=run.result,
        scenarios=run.scenarios, current_run_id=run_id,
    )
    assert not _click(page, "Generate").exception
    assert run_store.load_run(run_id).commentary == "Fresh"


def test_unusable_beta_is_capped_with_a_warning():
    raw = RawFinancialData(ticker="TCS", company_name="TCS", beta=0.066)
    page = _page("02_assumptions.py", ticker="TCS", raw_data=raw)
    assert not page.exception
    assert any("beta is 0.07" in w.value for w in page.warning)


def test_company_sales_to_capital_is_used_and_explained():
    raw = RawFinancialData(
        ticker="X", company_name="X", sales_to_capital_5y=1.27, sales_to_capital_overall=0.88
    )
    page = _page("02_assumptions.py", ticker="X", raw_data=raw)
    assert not page.exception
    assert next(n.value for n in page.number_input if "Sales-to-Capital" in n.label) == 1.27
    assert any("overall: 0.88" in c.value for c in page.caption)


@pytest.mark.parametrize("ratio, warned", [(0.5, True), (4.0, False)])
def test_warns_when_growth_lowers_the_value(ratio, warned):
    raw = RawFinancialData(
        ticker="X", company_name="X", market_cap=1000, avg_operating_margin_5y=0.2,
        sales_to_capital_5y=ratio,
    )
    page = _page("02_assumptions.py", ticker="X", raw_data=raw)
    assert not page.exception
    assert any("Growth lowers the value" in w.value for w in page.warning) == warned


def test_delete_asks_first_and_removes_only_that_run(run):
    kept, removed = run_store.save_run(run), run_store.save_run(run)
    page = _page("06_saved_runs.py", current_run_id=removed)
    page.selectbox[1].set_value(removed).run()

    page = _click(page, "Delete Run")
    assert len(run_store.list_runs()) == 2          # nothing happens before the confirmation
    page = _click(page, "Cancel")
    assert not any("Yes" in b.label for b in page.button)
    assert len(run_store.list_runs()) == 2

    page.selectbox[1].set_value(removed)
    page = _click(_click(page, "Delete Run"), "Yes, delete it")
    assert not page.exception
    assert [r["run_id"] for r in run_store.list_runs()] == [kept]
    assert page.session_state["current_run_id"] is None
    assert any("Deleted" in s.value for s in page.success)


def test_choosing_another_run_drops_the_delete_question(run):
    first, second = run_store.save_run(run), run_store.save_run(run)
    page = _page("06_saved_runs.py")
    page.selectbox[1].set_value(first)
    page = _click(page, "Delete Run")
    page.selectbox[1].set_value(second).run()
    assert not any("Yes" in b.label for b in page.button)
    page.selectbox[1].set_value(first).run()
    assert not any("Yes" in b.label for b in page.button)


def test_deleting_the_last_run_shows_the_empty_page(run):
    run_store.save_run(run)
    page = _click(_click(_page("06_saved_runs.py"), "Delete Run"), "Yes, delete it")
    assert not page.exception
    assert any("No saved runs" in i.value for i in page.info)


def test_delete_run_reports_a_failure_and_ignores_a_missing_file(run, mocker):
    run_store.delete_run("missing")
    run_id = run_store.save_run(run)
    mocker.patch("pathlib.Path.unlink", side_effect=PermissionError("in use"))
    with pytest.raises(RunStoreError, match="could not be deleted"):
        run_store.delete_run(run_id)
