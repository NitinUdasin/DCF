"""
Node functions for the DCF pre-fill and commentary workflows.

Node execution order (pre-fill):
  fetch_data → sector_risk_check → tavily_qualitative_fetch → llm_suggest_inputs

Node execution order (commentary):
  prepare_llm_context → generate_commentary → extract_bull_bear_arguments
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

from dcf.logger import get_logger

if TYPE_CHECKING:
    from dcf.agent.state import AgentState

logger = get_logger(__name__)

# Sectors where DCF is unreliable
_NBFC_BANKING = {"banks", "banking", "nbfc", "financial services", "insurance", "private sector bank"}
_CYCLICAL = {
    "metals", "mining", "steel", "oil & gas", "commodities", "fertilisers", "real estate", "cement",
    # Yahoo Finance industry names for the same sectors
    "aluminum", "copper", "coal", "building materials", "agricultural inputs",
}


def node_fetch_data(state: AgentState) -> dict:
    """
    Fetches financial data from Fincrux (cache first), yfinance, and RBI concurrently.
    Populates raw_data in the state.
    """
    import datetime
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from dcf.data import fincrux_client, rbi_client, yfinance_client

    ticker = state["ticker"]
    logger.info("node_fetch_data: starting data fetch for ticker=%s", ticker)

    raw: dict = {
        "ticker": ticker,
        "data_sources": [],
        "fetch_errors": [],
        "fetch_timestamp": datetime.datetime.now().isoformat(),
    }

    def _fetch_fincrux():
        return fincrux_client.fetch_financials(
            ticker,
            consolidated=state.get("consolidated", True),
            force_refresh=state.get("force_refresh", False),
        )

    def _fetch_yfinance():
        logger.debug("Fetching yfinance data for %s", ticker)
        return yfinance_client.fetch_basic_financials(ticker)

    def _fetch_rbi():
        logger.debug("Fetching RBI/market defaults")
        return rbi_client.get_india_market_defaults()

    results: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {
            executor.submit(_fetch_fincrux): "fincrux",
            executor.submit(_fetch_yfinance): "yfinance",
            executor.submit(_fetch_rbi): "rbi",
        }
        for future in as_completed(futures):
            source = futures[future]
            try:
                results[source] = future.result()
                logger.info("Data source '%s' OK for %s", source, ticker)
            except fincrux_client.FincruxError as e:
                logger.error("Data source '%s' FAILED for %s: %s", source, ticker, e)
                raw["fetch_errors"].append(f"{source}: {e}")
            except Exception as e:
                logger.error("Data source '%s' FAILED for %s: %s", source, ticker, e, exc_info=True)
                raw["fetch_errors"].append(f"{source}: {e}")

    # Merge in a fixed order, whichever source answered first. Yahoo's live price, market cap,
    # shares and debt win over the cached Fincrux ones, but its blanks (0, NaN, "") and its
    # ticker-as-name fallback never overwrite a Fincrux value.
    raw.update(results.get("fincrux", {}))
    for key, value in results.get("yfinance", {}).items():
        is_blank = not value or value != value or (key == "company_name" and value == ticker)
        if not is_blank or key not in raw:
            raw[key] = value
    raw.update(results.get("rbi", {}))
    raw["data_sources"] = [s for s in ("fincrux", "yfinance", "rbi") if s in results]

    if raw.get("current_price"):
        raw["current_market_price"] = raw["current_price"]

    logger.info(
        "node_fetch_data complete: ticker=%s sources=%s errors=%s",
        ticker, raw["data_sources"], raw["fetch_errors"],
    )
    return {"raw_data": raw, "sector_warnings": [], "rationale": {}}


def node_sector_risk_check(state: AgentState) -> dict:
    """
    Rules-based sector risk analysis (no LLM calls).
    Sets sector_warnings based on sector, pledge, cyclicality.
    """
    raw = state.get("raw_data", {})
    sector = (raw.get("sector") or "").lower()
    pledge = float(raw.get("promoter_pledge_pct") or 0)
    ticker = raw.get("ticker", state.get("ticker", ""))

    logger.info(
        "node_sector_risk_check: ticker=%s sector=%r pledge=%.1f%%",
        ticker, sector, pledge * 100,
    )

    warnings: list[str] = []
    try:
        if any(s in sector for s in _NBFC_BANKING):
            warnings.append(
                "[WARNING] Banking/NBFC detected. DCF is not appropriate for financial institutions. "
                "Consider Dividend Discount Model (DDM) or Excess Return model."
            )
            logger.warning("Sector risk: NBFC/banking flag set for %s (sector=%r)", ticker, sector)

        if any(s in sector for s in _CYCLICAL):
            warnings.append(
                "[WARNING] Cyclical sector detected. Using last-year FCFF may distort valuation. "
                "Recommended: average FCFF over a full 5–7 year business cycle."
            )
            logger.warning("Sector risk: cyclical flag set for %s (sector=%r)", ticker, sector)

        if pledge > 0.30:
            warnings.append(
                f"[WARNING] High promoter pledge ({pledge:.1%} > 30%). "
                "Pledged shares can be force-sold if the stock falls — elevated downside risk."
            )
            logger.warning("Sector risk: high promoter pledge %.1f%% for %s", pledge * 100, ticker)

    except Exception:
        logger.exception("node_sector_risk_check failed for ticker=%s", ticker)

    logger.info(
        "node_sector_risk_check complete: %d warning(s) for %s", len(warnings), ticker
    )
    return {"sector_warnings": warnings}


def node_tavily_qualitative_fetch(state: AgentState) -> dict:
    """Fetches qualitative company and sector data from Tavily (if available)."""
    from dcf.data.tavily_client import (
        is_available,
        search_company_qualitative,
        search_sector_outlook,
    )

    ticker = state.get("ticker", "")
    logger.info("node_tavily_qualitative_fetch: ticker=%s", ticker)

    if not is_available():
        logger.info("Tavily not available — skipping qualitative fetch for %s", ticker)
        return {"tavily_search_results": [], "sector_outlook": ""}

    raw = state.get("raw_data", {})
    company_name = raw.get("company_name", ticker)
    sector = raw.get("sector", "")

    try:
        news = search_company_qualitative(company_name, query_type="news_sentiment")
        outlook = search_sector_outlook(sector)
        logger.info(
            "Tavily fetch OK for %s: news=%d chars, outlook=%d chars",
            company_name, len(news), len(outlook),
        )
        return {"tavily_search_results": [news], "sector_outlook": outlook}
    except Exception as e:
        logger.error("node_tavily_qualitative_fetch failed for %s: %s", ticker, e, exc_info=True)
        return {"tavily_search_results": [], "sector_outlook": ""}


def node_llm_suggest_inputs(state: AgentState) -> dict:
    """
    Calls Claude to suggest DCF input parameters from raw financial data.
    Returns suggested_inputs dict and rationale dict.
    Gracefully skips if ANTHROPIC_API_KEY is not set.
    """
    ticker = state.get("ticker", "")

    if not os.getenv("ANTHROPIC_API_KEY"):
        logger.info("ANTHROPIC_API_KEY not set — skipping LLM input suggestions for %s", ticker)
        return {"final_suggested_inputs": {}, "rationale": {}, "error": None}

    from anthropic import Anthropic

    from dcf.agent.prompts import INPUT_SUGGESTION_PROMPT, SYSTEM_PROMPT

    raw = state.get("raw_data", {})
    sector_outlook = state.get("sector_outlook", "")
    news = " | ".join(state.get("tavily_search_results", []))

    logger.info(
        "node_llm_suggest_inputs: calling Claude for %s (%s, sector=%s)",
        ticker, raw.get("company_name", ticker), raw.get("sector", "Unknown"),
    )

    try:
        prompt = INPUT_SUGGESTION_PROMPT.format(
            company_name=raw.get("company_name", ticker),
            ticker=ticker,
            sector=raw.get("sector", "Unknown"),
            financial_year=raw.get("financial_year", "FY25"),
            current_revenue=float(raw.get("current_revenue") or 0),
            revenue_cagr_3y=float(raw.get("revenue_cagr_3y") or 0),
            revenue_cagr_5y=float(raw.get("revenue_cagr_5y") or 0),
            last_operating_margin=float(raw.get("last_operating_margin") or 0),
            avg_operating_margin_5y=float(raw.get("avg_operating_margin_5y") or 0),
            debt_to_equity=float(raw.get("debt_to_equity") or 0),
            roce=float(raw.get("roce") or 0),
            beta=float(raw.get("beta") or 1.0),
            promoter_pledge=(
                "Not available"
                if raw.get("promoter_pledge_pct") is None
                else f"{float(raw['promoter_pledge_pct']):.1%}"
            ),
            risk_free_rate=float(raw.get("risk_free_rate") or 0.07),
            equity_risk_premium=float(raw.get("erp") or 0.08),
            sector_outlook=sector_outlook or "Not available",
            news_sentiment=news or "Not available",
        )

        client = Anthropic()
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        content = message.content[0].text.strip()
        logger.debug("LLM raw response (%d chars): %.200s...", len(content), content)

        # Strip markdown code fences if present
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]

        parsed = json.loads(content)
        logger.debug("LLM parsed JSON keys: %s", list(parsed.keys()))

        suggestions = {
            "revenue_growth_rate": parsed.get("revenue_growth_rate"),
            "stable_growth_rate": parsed.get("stable_growth_rate"),
            "operating_margin": parsed.get("operating_margin"),
        }
        rationale = {
            k.replace("_rationale", ""): v
            for k, v in parsed.items()
            if k.endswith("_rationale")
        }

        logger.info(
            "LLM suggestions for %s: growth=%.4f%% margin=%.4f%% stable_g=%.4f%%",
            ticker,
            float(suggestions.get("revenue_growth_rate") or 0),
            float(suggestions.get("operating_margin") or 0),
            float(suggestions.get("stable_growth_rate") or 0),
        )
        return {"final_suggested_inputs": suggestions, "rationale": rationale, "error": None}

    except json.JSONDecodeError as e:
        logger.error(
            "node_llm_suggest_inputs: JSON parse error for %s: %s. Raw content: %.300s",
            ticker, e, content if "content" in dir() else "N/A",
        )
        return {"final_suggested_inputs": {}, "rationale": {}, "error": f"JSON parse error: {e}"}
    except Exception as e:
        logger.exception("node_llm_suggest_inputs failed for ticker=%s", ticker)
        return {"final_suggested_inputs": {}, "rationale": {}, "error": str(e)}


def node_prepare_llm_context(state: AgentState) -> dict:
    """
    Formats ValuationResult + scenarios into a readable context block for commentary.
    """
    ticker = state.get("ticker", "")
    logger.info("node_prepare_llm_context: ticker=%s", ticker)
    try:
        result_dict = state.get("valuation_result") or {}
        warnings = result_dict.get("warnings", [])
        warnings_text = "\n".join(f"• {w}" for w in warnings) if warnings else "None"
        logger.debug("Commentary context: %d warnings for %s", len(warnings), ticker)
        return {
            "sector_warnings": state.get("sector_warnings", []),
        }
    except Exception:
        logger.exception("node_prepare_llm_context failed for ticker=%s", ticker)
        return {"sector_warnings": []}


def node_generate_commentary(state: AgentState) -> dict:
    """
    Calls Claude to generate a 400-word investment commentary.
    Skips gracefully if ANTHROPIC_API_KEY is not set.
    """
    ticker = state.get("ticker", "")

    if not os.getenv("ANTHROPIC_API_KEY"):
        logger.info("ANTHROPIC_API_KEY not set — skipping commentary for %s", ticker)
        return {
            "commentary_markdown": "_AI commentary unavailable. Set ANTHROPIC_API_KEY to enable._",
            "bull_arguments": [],
            "bear_arguments": [],
        }

    from anthropic import Anthropic

    from dcf.agent.prompts import COMMENTARY_PROMPT, SYSTEM_PROMPT

    logger.info("node_generate_commentary: generating for %s", ticker)

    result_dict = state.get("valuation_result") or {}
    raw = state.get("raw_data", {})
    warnings = result_dict.get("warnings", [])
    warnings_text = "\n".join(
        f"• {w.replace('[WARNING] ', '').replace('[ERROR] ', '')}" for w in warnings
    ) or "None"

    try:
        prompt = COMMENTARY_PROMPT.format(
            company_name=raw.get("company_name", ticker),
            ticker=ticker,
            intrinsic_value_per_share=float(result_dict.get("intrinsic_value_per_share") or 0),
            current_market_price=float(result_dict.get("current_market_price") or 0),
            margin_of_safety=float(result_dict.get("margin_of_safety") or 0),
            wacc=float(result_dict.get("wacc") or 0),
            cost_of_equity=float(result_dict.get("cost_of_equity") or 0),
            stable_growth_rate=float(raw.get("stable_growth_rate") or 0.06),
            revenue_growth_rate=float(raw.get("revenue_growth_rate") or 0.12),
            operating_margin=float(raw.get("operating_margin") or 0.18),
            tv_as_pct_of_ev=float(result_dict.get("tv_as_pct_of_ev") or 0),
            scenarios_summary=state.get("scenarios_summary") or "Not computed.",
            warnings_text=warnings_text,
        )

        client = Anthropic()
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        full_text = message.content[0].text
        logger.debug("Commentary generated: %d chars for %s", len(full_text), ticker)

        import re
        bull_match = re.search(r"BULL_ARGUMENTS:\s*(\[.*?\])", full_text, re.DOTALL)
        bear_match = re.search(r"BEAR_ARGUMENTS:\s*(\[.*?\])", full_text, re.DOTALL)

        bull_args: list[str] = json.loads(bull_match.group(1)) if bull_match else []
        bear_args: list[str] = json.loads(bear_match.group(1)) if bear_match else []

        commentary = re.sub(r"BULL_ARGUMENTS:.*?(\])", "", full_text, flags=re.DOTALL).strip()
        commentary = re.sub(r"BEAR_ARGUMENTS:.*?(\])", "", commentary, flags=re.DOTALL).strip()

        logger.info(
            "Commentary OK for %s: %d chars, %d bull args, %d bear args",
            ticker, len(commentary), len(bull_args), len(bear_args),
        )
        return {
            "commentary_markdown": commentary,
            "bull_arguments": bull_args,
            "bear_arguments": bear_args,
        }

    except json.JSONDecodeError as e:
        logger.error(
            "node_generate_commentary: JSON parse error for bull/bear args (%s): %s",
            ticker, e,
        )
        return {
            "commentary_markdown": full_text if "full_text" in dir() else "_Commentary parse error._",
            "bull_arguments": [],
            "bear_arguments": [],
        }
    except Exception as e:
        logger.exception("node_generate_commentary failed for ticker=%s", ticker)
        return {
            "commentary_markdown": f"_Commentary generation failed: {e}_",
            "bull_arguments": [],
            "bear_arguments": [],
        }
