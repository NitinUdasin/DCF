"""LangGraph tool definitions for the DCF agent."""

from __future__ import annotations

from langchain_core.tools import tool


@tool
def get_current_gsec_yield() -> float:
    """Fetches the live 10-year Indian G-Sec yield as the risk-free rate.
    Returns a decimal fraction (e.g. 0.0715 = 7.15%).
    """
    from dcf.data.rbi_client import fetch_gsec_yield
    return fetch_gsec_yield()


@tool
def search_web(query: str) -> str:
    """Searches the web via Tavily for qualitative company or sector data.
    Use for: analyst price targets, recent earnings news, sector outlook.
    Returns a text snippet (max 1500 chars).
    """
    from dcf.data.tavily_client import search_company_qualitative
    return search_company_qualitative(query, query_type="news_sentiment")


@tool
def get_historical_revenue_cagr(ticker: str, years: int = 5) -> float:
    """Returns the revenue CAGR for the given NSE ticker over N years.
    Data sourced from Screener.in. Returns 0.0 if data unavailable.
    """
    from dcf.data.screener_client import (
        compute_revenue_metrics,
        fetch_screener_data,
        parse_income_statement,
    )
    data = fetch_screener_data(ticker, consolidated=True)
    if data["error"]:
        return 0.0
    income_df = parse_income_statement(data)
    metrics = compute_revenue_metrics(income_df)
    return metrics.get(f"revenue_cagr_{years}y", 0.0)


@tool
def get_india_erp() -> float:
    """Returns the current India Equity Risk Premium (Damodaran estimate).
    Returns a decimal fraction (e.g. 0.08 = 8%).
    """
    from dcf.data.rbi_client import INDIA_ERP_DEFAULT
    return INDIA_ERP_DEFAULT


ALL_TOOLS = [get_current_gsec_yield, search_web, get_historical_revenue_cagr, get_india_erp]
