"""
LangGraph StateGraph definitions.

Two subgraphs:
  1. prefill_graph — runs before user confirms inputs; fetches data + suggests parameters
  2. commentary_graph — runs after valuation; generates investment narrative

Both graphs are compiled once and reused across Streamlit sessions.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from dcf.agent.nodes import (
    node_fetch_data,
    node_generate_commentary,
    node_llm_suggest_inputs,
    node_prepare_llm_context,
    node_sector_risk_check,
    node_tavily_qualitative_fetch,
)
from dcf.agent.state import AgentState
from dcf.logger import get_logger

logger = get_logger(__name__)


def build_prefill_graph():
    """
    Pre-fill graph: fetch → sector_risk_check → tavily → llm_suggest → END

    Input state keys needed: ticker
    Output state keys populated: raw_data, sector_warnings, tavily_search_results,
                                  sector_outlook, final_suggested_inputs, rationale
    """
    logger.debug("Building pre-fill LangGraph")
    try:
        builder = StateGraph(AgentState)
        builder.add_node("fetch_data", node_fetch_data)
        builder.add_node("sector_risk_check", node_sector_risk_check)
        builder.add_node("tavily_qualitative_fetch", node_tavily_qualitative_fetch)
        builder.add_node("llm_suggest_inputs", node_llm_suggest_inputs)

        builder.add_edge(START, "fetch_data")
        builder.add_edge("fetch_data", "sector_risk_check")
        builder.add_edge("sector_risk_check", "tavily_qualitative_fetch")
        builder.add_edge("tavily_qualitative_fetch", "llm_suggest_inputs")
        builder.add_edge("llm_suggest_inputs", END)

        graph = builder.compile()
        logger.info("Pre-fill graph compiled successfully")
        return graph
    except Exception:
        logger.exception("build_prefill_graph failed")
        raise


def build_commentary_graph():
    """
    Commentary graph: prepare_context → generate_commentary → END

    Input state keys needed: valuation_result, raw_data, scenarios_summary, sector_warnings
    Output state keys populated: commentary_markdown, bull_arguments, bear_arguments
    """
    logger.debug("Building commentary LangGraph")
    try:
        builder = StateGraph(AgentState)
        builder.add_node("prepare_llm_context", node_prepare_llm_context)
        builder.add_node("generate_commentary", node_generate_commentary)

        builder.add_edge(START, "prepare_llm_context")
        builder.add_edge("prepare_llm_context", "generate_commentary")
        builder.add_edge("generate_commentary", END)

        graph = builder.compile()
        logger.info("Commentary graph compiled successfully")
        return graph
    except Exception:
        logger.exception("build_commentary_graph failed")
        raise


# Module-level compiled graphs (lazy initialization avoids import-time overhead)
_prefill_graph = None
_commentary_graph = None


def get_prefill_graph():
    global _prefill_graph
    if _prefill_graph is None:
        logger.debug("Lazy-initialising pre-fill graph")
        _prefill_graph = build_prefill_graph()
    return _prefill_graph


def get_commentary_graph():
    global _commentary_graph
    if _commentary_graph is None:
        logger.debug("Lazy-initialising commentary graph")
        _commentary_graph = build_commentary_graph()
    return _commentary_graph


def run_prefill(ticker: str) -> dict:
    """
    Convenience function: runs the pre-fill graph for a given ticker.
    Returns the final AgentState as a dict.
    """
    logger.info("run_prefill: starting for ticker=%s", ticker)
    initial_state: dict = {
        "ticker": ticker,
        "raw_data": {},
        "tavily_search_results": [],
        "sector_outlook": "",
        "suggested_revenue_growth": None,
        "suggested_operating_margin": None,
        "suggested_stable_growth": None,
        "suggested_reinvestment_method": None,
        "suggested_reinvestment_value": None,
        "rationale": {},
        "sector_warnings": [],
        "final_suggested_inputs": None,
        "valuation_result": None,
        "scenarios_summary": None,
        "commentary_markdown": None,
        "bull_arguments": [],
        "bear_arguments": [],
        "messages": [],
        "error": None,
    }
    try:
        graph = get_prefill_graph()
        result = graph.invoke(initial_state)
        logger.info(
            "run_prefill complete for %s: suggestions=%s errors=%s",
            ticker,
            list((result.get("final_suggested_inputs") or {}).keys()),
            result.get("raw_data", {}).get("fetch_errors", []),
        )
        return result
    except Exception:
        logger.exception("run_prefill FAILED for ticker=%s", ticker)
        raise


def run_commentary(
    valuation_result_dict: dict,
    raw_data: dict,
    scenarios_summary: str,
    sector_warnings: list[str],
) -> dict:
    """
    Convenience function: runs the commentary graph.
    Returns the final AgentState as a dict.
    """
    ticker = raw_data.get("ticker", "")
    logger.info("run_commentary: starting for ticker=%s", ticker)

    initial_state: dict = {
        "ticker": ticker,
        "raw_data": raw_data,
        "tavily_search_results": [],
        "sector_outlook": "",
        "suggested_revenue_growth": None,
        "suggested_operating_margin": None,
        "suggested_stable_growth": None,
        "suggested_reinvestment_method": None,
        "suggested_reinvestment_value": None,
        "rationale": {},
        "sector_warnings": sector_warnings,
        "final_suggested_inputs": None,
        "valuation_result": valuation_result_dict,
        "scenarios_summary": scenarios_summary,
        "commentary_markdown": None,
        "bull_arguments": [],
        "bear_arguments": [],
        "messages": [],
        "error": None,
    }
    try:
        graph = get_commentary_graph()
        result = graph.invoke(initial_state)
        logger.info(
            "run_commentary complete for %s: commentary=%d chars",
            ticker, len(result.get("commentary_markdown") or ""),
        )
        return result
    except Exception:
        logger.exception("run_commentary FAILED for ticker=%s", ticker)
        raise
