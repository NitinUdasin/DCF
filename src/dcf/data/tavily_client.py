"""
Tavily search client for qualitative company and sector data.

Used by the LangGraph agent to fetch analyst price targets, news sentiment,
and sector outlook articles.
"""

from __future__ import annotations

import os
from typing import Optional

from dcf.logger import get_logger

logger = get_logger(__name__)


def _get_client():
    """Returns a Tavily client, or None if API key is not configured."""
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        logger.debug("TAVILY_API_KEY not set — Tavily search disabled")
        return None
    try:
        from tavily import TavilyClient
        return TavilyClient(api_key=api_key)
    except ImportError:
        logger.warning("tavily-python package not installed — Tavily search disabled")
        return None
    except Exception as e:
        logger.warning("Failed to initialise Tavily client: %s", e)
        return None


def search_company_qualitative(
    company_name: str,
    query_type: str = "analyst_target",
    max_results: int = 3,
) -> str:
    """
    Searches for qualitative company data via Tavily.

    query_type options:
        "analyst_target"       — consensus analyst price target
        "news_sentiment"       — recent news and market sentiment
        "management_commentary" — management guidance and commentary

    Returns a raw text snippet (max ~1500 chars) for LLM summarization.
    Returns empty string if Tavily is not configured or search fails.
    """
    client = _get_client()
    if not client:
        return ""

    query_templates = {
        "analyst_target": f"{company_name} NSE analyst target price consensus 2024 2025",
        "news_sentiment": f"{company_name} NSE latest news earnings results 2025",
        "management_commentary": f"{company_name} management guidance outlook FY25 FY26 annual report",
    }
    query = query_templates.get(query_type, f"{company_name} {query_type}")
    logger.info("search_company_qualitative: company=%r type=%s", company_name, query_type)

    try:
        response = client.search(
            query=query,
            search_depth="basic",
            max_results=max_results,
            include_raw_content=False,
        )
        snippets = [r.get("content", "") for r in response.get("results", [])]
        combined = " | ".join(snippets)
        result = combined[:1500]
        logger.debug(
            "search_company_qualitative: %d results, %d chars returned",
            len(snippets), len(result),
        )
        return result
    except Exception as e:
        logger.warning("search_company_qualitative failed for %r: %s", company_name, e)
        return ""


def search_sector_outlook(sector: str) -> str:
    """
    Searches for recent sector outlook articles for Indian markets.
    Returns a raw text snippet for LLM summarization.
    """
    client = _get_client()
    if not client:
        return ""

    query = f"India {sector} sector outlook growth 2025 2026 NSE"
    logger.info("search_sector_outlook: sector=%r", sector)

    try:
        response = client.search(
            query=query,
            search_depth="basic",
            max_results=2,
            include_raw_content=False,
        )
        snippets = [r.get("content", "") for r in response.get("results", [])]
        result = " | ".join(snippets)[:1500]
        logger.debug("search_sector_outlook: %d chars returned for sector=%r", len(result), sector)
        return result
    except Exception as e:
        logger.warning("search_sector_outlook failed for sector=%r: %s", sector, e)
        return ""


def fetch_analyst_price_target(ticker: str, company_name: str) -> Optional[float]:
    """
    Attempts to extract consensus analyst price target from web search.
    Returns float in ₹ or None if not reliably found.
    """
    client = _get_client()
    if not client:
        return None

    query = f"{company_name} {ticker} NSE analyst target price 12 month consensus ₹"
    logger.info("fetch_analyst_price_target: %s (%s)", ticker, company_name)

    try:
        response = client.search(
            query=query,
            search_depth="advanced",
            max_results=3,
            include_raw_content=False,
        )
        import re
        for result in response.get("results", []):
            content = result.get("content", "")
            match = re.search(
                r"(?:target price|TP|price target)[\s:of₹]+([0-9,]+)", content, re.IGNORECASE
            )
            if match:
                try:
                    price = float(match.group(1).replace(",", ""))
                    if 10 < price < 1_000_000:
                        logger.info(
                            "Analyst price target found for %s: ₹%.2f", ticker, price
                        )
                        return price
                except ValueError:
                    continue
        logger.debug("No analyst price target found for %s", ticker)
    except Exception as e:
        logger.warning("fetch_analyst_price_target failed for %s: %s", ticker, e)

    return None


def is_available() -> bool:
    """Returns True if Tavily is configured and importable."""
    available = _get_client() is not None
    logger.debug("Tavily is_available: %s", available)
    return available
