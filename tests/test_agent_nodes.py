"""
Tests for dcf.agent.nodes.
LLM calls mocked via pytest-mock to avoid live API calls.
"""

import json

import pytest

from dcf.agent.nodes import (
    node_generate_commentary,
    node_llm_suggest_inputs,
    node_sector_risk_check,
    node_tavily_qualitative_fetch,
)

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def base_state():
    return {
        "ticker": "TCS",
        "raw_data": {
            "ticker": "TCS",
            "company_name": "Tata Consultancy Services",
            "sector": "Technology",
            "current_revenue": 240000.0,
            "revenue_cagr_3y": 0.12,
            "revenue_cagr_5y": 0.10,
            "last_operating_margin": 0.24,
            "avg_operating_margin_5y": 0.24,
            "debt_to_equity": 0.03,
            "roce": 0.56,
            "beta": 0.85,
            "promoter_pledge_pct": 0.0,
            "risk_free_rate": 0.07,
            "erp": 0.08,
        },
        "tavily_search_results": [],
        "sector_outlook": "",
        "sector_warnings": [],
        "rationale": {},
        "final_suggested_inputs": None,
        "valuation_result": None,
        "scenarios_summary": None,
        "commentary_markdown": None,
        "bull_arguments": [],
        "bear_arguments": [],
        "messages": [],
        "error": None,
    }

@pytest.fixture
def banking_state(base_state):
    banking = dict(base_state)
    banking["raw_data"] = dict(base_state["raw_data"])
    banking["raw_data"]["sector"] = "Private Sector Bank"
    banking["raw_data"]["company_name"] = "HDFC Bank"
    banking["raw_data"]["promoter_pledge_pct"] = 0.0
    banking["ticker"] = "HDFCBANK"
    return banking

@pytest.fixture
def high_pledge_state(base_state):
    state = dict(base_state)
    state["raw_data"] = dict(base_state["raw_data"])
    state["raw_data"]["sector"] = "Consumer"
    state["raw_data"]["promoter_pledge_pct"] = 0.45
    return state

@pytest.fixture
def cyclical_state(base_state):
    state = dict(base_state)
    state["raw_data"] = dict(base_state["raw_data"])
    state["raw_data"]["sector"] = "Metals"
    return state


# ── sector_risk_check tests ───────────────────────────────────────────────────

class TestSectorRiskCheck:
    def test_no_warnings_for_it_company(self, base_state):
        result = node_sector_risk_check(base_state)
        assert result["sector_warnings"] == []

    def test_banking_flag(self, banking_state):
        result = node_sector_risk_check(banking_state)
        assert any("Banking/NBFC" in w for w in result["sector_warnings"])

    def test_cyclical_flag(self, cyclical_state):
        result = node_sector_risk_check(cyclical_state)
        assert any("Cyclical" in w or "cyclical" in w.lower() for w in result["sector_warnings"])

    def test_high_pledge_flag(self, high_pledge_state):
        result = node_sector_risk_check(high_pledge_state)
        assert any("pledge" in w.lower() for w in result["sector_warnings"])

    def test_pledge_below_threshold_no_warning(self, base_state):
        state = dict(base_state)
        state["raw_data"] = dict(base_state["raw_data"])
        state["raw_data"]["promoter_pledge_pct"] = 0.25
        result = node_sector_risk_check(state)
        assert not any("pledge" in w.lower() for w in result["sector_warnings"])


# ── tavily tests ──────────────────────────────────────────────────────────────

class TestTavilyNode:
    def test_returns_empty_when_tavily_unavailable(self, base_state, mocker):
        mocker.patch("dcf.data.tavily_client.is_available", return_value=False)
        result = node_tavily_qualitative_fetch(base_state)
        assert result["tavily_search_results"] == []
        assert result["sector_outlook"] == ""

    def test_returns_snippets_when_available(self, base_state, mocker):
        mocker.patch("dcf.data.tavily_client.is_available", return_value=True)
        mocker.patch(
            "dcf.data.tavily_client.search_company_qualitative",
            return_value="TCS Q4 results: revenue up 12%",
        )
        mocker.patch("dcf.data.tavily_client.search_sector_outlook", return_value="IT sector outlook positive.")
        result = node_tavily_qualitative_fetch(base_state)
        assert len(result["tavily_search_results"]) > 0
        assert result["sector_outlook"] != ""


# ── llm_suggest_inputs tests ──────────────────────────────────────────────────

class TestLlmSuggestInputs:
    def test_skips_gracefully_without_api_key(self, base_state, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        result = node_llm_suggest_inputs(base_state)
        assert result["final_suggested_inputs"] == {}
        assert result["error"] is None

    def test_parses_valid_json_response(self, base_state, mocker, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-key")
        mock_response_json = {
            "revenue_growth_rate": 0.12,
            "revenue_growth_rate_rationale": "Based on 5Y CAGR of 10%.",
            "stable_growth_rate": 0.06,
            "stable_growth_rate_rationale": "India nominal GDP ceiling.",
            "operating_margin": 0.24,
            "operating_margin_rationale": "In line with 5Y average.",
        }

        mock_msg = mocker.MagicMock()
        mock_msg.content = [mocker.MagicMock(text=json.dumps(mock_response_json))]
        mock_client = mocker.MagicMock()
        mock_client.messages.create.return_value = mock_msg
        mocker.patch("anthropic.Anthropic", return_value=mock_client)

        result = node_llm_suggest_inputs(base_state)
        assert result["final_suggested_inputs"].get("revenue_growth_rate") == pytest.approx(0.12)
        assert result["final_suggested_inputs"].get("operating_margin") == pytest.approx(0.24)
        assert "revenue_growth_rate" in result["rationale"]

    def test_handles_malformed_json_gracefully(self, base_state, mocker, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-key")
        mock_msg = mocker.MagicMock()
        mock_msg.content = [mocker.MagicMock(text="This is not JSON at all")]
        mock_client = mocker.MagicMock()
        mock_client.messages.create.return_value = mock_msg
        mocker.patch("anthropic.Anthropic", return_value=mock_client)

        result = node_llm_suggest_inputs(base_state)
        assert result["final_suggested_inputs"] == {}
        assert result["error"] is not None


# ── generate_commentary tests ─────────────────────────────────────────────────

class TestGenerateCommentary:
    def test_skips_gracefully_without_api_key(self, base_state, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        state = dict(base_state)
        state["valuation_result"] = {"intrinsic_value_per_share": 4000.0, "current_market_price": 3800.0}
        result = node_generate_commentary(state)
        assert "unavailable" in result["commentary_markdown"].lower()

    def test_returns_commentary_and_arguments(self, base_state, mocker, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-key")
        mock_text = """
## Business Overview
TCS is a leading IT services company.

## Valuation Analysis
The DCF model suggests 5% upside.

## Key Risks
• Competition risk
• Currency risk

## Conclusion
Hold at current levels.

BULL_ARGUMENTS: ["Strong margin profile", "Dominant market position"]
BEAR_ARGUMENTS: ["Slowing demand", "Wage inflation"]
"""
        mock_msg = mocker.MagicMock()
        mock_msg.content = [mocker.MagicMock(text=mock_text)]
        mock_client = mocker.MagicMock()
        mock_client.messages.create.return_value = mock_msg
        mocker.patch("anthropic.Anthropic", return_value=mock_client)

        state = dict(base_state)
        state["valuation_result"] = {
            "intrinsic_value_per_share": 4000.0, "current_market_price": 3800.0,
            "margin_of_safety": 0.05, "wacc": 0.12, "cost_of_equity": 0.148,
            "tv_as_pct_of_ev": 0.65, "warnings": [],
        }
        result = node_generate_commentary(state)
        assert len(result["bull_arguments"]) == 2
        assert len(result["bear_arguments"]) == 2
        assert "Business Overview" in result["commentary_markdown"]


# ── workflow tests ────────────────────────────────────────────────────────────

def test_run_commentary_works_without_api_key(monkeypatch):
    from dcf.agent.graph import run_commentary

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = run_commentary({"warnings": []}, {"ticker": "TCS"}, "Base: 100", ["flag"])
    assert "unavailable" in result["commentary_markdown"].lower()
    assert result["sector_warnings"] == ["flag"]
    assert result["ticker"] == "TCS"
