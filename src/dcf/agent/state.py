"""AgentState TypedDict for the LangGraph DCF pre-fill and commentary graphs."""

from __future__ import annotations

from typing import Annotated, Optional

from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


class AgentState(TypedDict):
    # ── Input ──────────────────────────────────────────────────────────────
    ticker: str
    raw_data: dict                        # RawFinancialData serialized as dict

    # ── Fetched qualitative data ───────────────────────────────────────────
    tavily_search_results: list[str]      # Raw snippets from Tavily
    sector_outlook: str                   # Sector outlook text

    # ── Suggested input fields ─────────────────────────────────────────────
    suggested_revenue_growth: Optional[float]
    suggested_operating_margin: Optional[float]
    suggested_stable_growth: Optional[float]
    suggested_reinvestment_method: Optional[str]   # "reinvestment_rate" | "sales_to_capital"
    suggested_reinvestment_value: Optional[float]

    # ── Rationale strings (shown in UI) ───────────────────────────────────
    rationale: dict[str, str]            # field_name → explanation string

    # ── Sector risk flags ──────────────────────────────────────────────────
    sector_warnings: list[str]           # warning strings from rules-based checks

    # ── Final aggregated suggestions ───────────────────────────────────────
    final_suggested_inputs: Optional[dict]   # maps DCFInputs field names → values

    # ── Post-valuation commentary ──────────────────────────────────────────
    valuation_result: Optional[dict]         # ValuationResult serialized
    scenarios_summary: Optional[str]         # Text summary of Bear/Base/Bull
    commentary_markdown: Optional[str]       # Final LLM narrative output
    bull_arguments: list[str]
    bear_arguments: list[str]

    # ── LLM message history ────────────────────────────────────────────────
    messages: Annotated[list, add_messages]

    # ── Error handling ─────────────────────────────────────────────────────
    error: Optional[str]
