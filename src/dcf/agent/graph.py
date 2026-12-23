"""
Agent workflows: each runs its node functions in order.

  1. run_prefill — before the user confirms inputs; fetches data + suggests parameters
  2. run_commentary — after valuation; generates the investment narrative

Plain calls rather than LangGraph: both flows are linear, and LangGraph loads a native library
(meteorjson) that Windows Application Control blocks on some machines.
"""

from __future__ import annotations

from collections.abc import Callable

from dcf.agent.nodes import (
    node_fetch_data,
    node_generate_commentary,
    node_llm_suggest_inputs,
    node_prepare_llm_context,
    node_sector_risk_check,
    node_tavily_qualitative_fetch,
)
from dcf.logger import get_logger

logger = get_logger(__name__)

_PREFILL_NODES = (
    node_fetch_data,
    node_sector_risk_check,
    node_tavily_qualitative_fetch,
    node_llm_suggest_inputs,
)
_COMMENTARY_NODES = (node_prepare_llm_context, node_generate_commentary)


def _run(nodes: tuple[Callable[[dict], dict], ...], state: dict) -> dict:
    """Runs the nodes in order; each one's returned keys replace those in the state."""
    for node in nodes:
        state = {**state, **node(state)}
    return state


def run_prefill(ticker: str, consolidated: bool = True, force_refresh: bool = False) -> dict:
    """
    Convenience function: runs the pre-fill nodes for a given ticker.
    Returns the final AgentState as a dict.
    """
    logger.info("run_prefill: starting for ticker=%s", ticker)
    initial_state: dict = {
        "ticker": ticker,
        "consolidated": consolidated,
        "force_refresh": force_refresh,
        "raw_data": {},
        "tavily_search_results": [],
        "sector_outlook": "",
        "suggested_revenue_growth": None,
        "suggested_operating_margin": None,
        "suggested_stable_growth": None,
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
        result = _run(_PREFILL_NODES, initial_state)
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
    Convenience function: runs the commentary nodes.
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
        result = _run(_COMMENTARY_NODES, initial_state)
        logger.info(
            "run_commentary complete for %s: commentary=%d chars",
            ticker, len(result.get("commentary_markdown") or ""),
        )
        return result
    except Exception:
        logger.exception("run_commentary FAILED for ticker=%s", ticker)
        raise
