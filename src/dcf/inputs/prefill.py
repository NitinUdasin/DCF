"""Starting values for growth, margin and sales-to-capital on the Assumptions page."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dcf.data.data_models import RawFinancialData

GENERIC_GROWTH = 0.15
GENERIC_MARGIN = 0.18
GENERIC_SALES_TO_CAPITAL = 2.5
# One-off events (mergers, write-offs, revaluations) can push the 5-year ratio far outside this
SALES_TO_CAPITAL_LIMITS = (0.2, 5.0)


def _suggested(suggestions: dict, key: str) -> float | None:
    """The AI's value as a decimal fraction. It may answer 5.5 for 5.5%, so >1 means percent."""
    value = suggestions.get(key)
    if value is None:
        return None
    return float(value) / 100 if float(value) > 1.0 else float(value)


def starting_growth(suggestions: dict, raw: RawFinancialData | None) -> tuple[float, str]:
    """Year-1 revenue growth and where it comes from: AI, else 5Y CAGR, else 3Y, else generic."""
    value = _suggested(suggestions, "revenue_growth_rate")
    if value is not None:
        return value, "AI suggestion"
    # 0 means unavailable in RawFinancialData
    if raw and raw.revenue_cagr_5y:
        return raw.revenue_cagr_5y, f"company's 5-year revenue CAGR ({raw.revenue_cagr_5y:.1%})"
    if raw and raw.revenue_cagr_3y:
        return raw.revenue_cagr_3y, f"company's 3-year revenue CAGR ({raw.revenue_cagr_3y:.1%})"
    return GENERIC_GROWTH, "generic default, not company data — please review"


def starting_margin(suggestions: dict, raw: RawFinancialData | None) -> tuple[float, str]:
    """EBIT margin and where it comes from: AI, else 5Y average, else generic."""
    value = _suggested(suggestions, "operating_margin")
    if value is not None:
        return value, "AI suggestion"
    if raw and raw.avg_operating_margin_5y:
        margin = raw.avg_operating_margin_5y
        return margin, f"company's average EBIT margin, up to 5 years ({margin:.1%})"
    return GENERIC_MARGIN, "generic default, not company data — please review"


def starting_sales_to_capital(raw: RawFinancialData | None) -> tuple[float, str]:
    """
    Sales-to-capital ratio and where it comes from: 5-year ratio on new capital, else the overall
    ratio, else generic. Always calculated, never an AI suggestion.
    """
    if raw and raw.sales_to_capital_5y:
        value, source = raw.sales_to_capital_5y, "company's 5-year ratio on new capital"
    elif raw and raw.sales_to_capital_overall:
        value, source = raw.sales_to_capital_overall, "company's overall ratio"
    else:
        return GENERIC_SALES_TO_CAPITAL, "generic default, not company data — please review"
    low, high = SALES_TO_CAPITAL_LIMITS
    if not low <= value <= high:
        source += f" ({value:.2f}), limited to {low}–{high}; please review"
    return min(max(value, low), high), source
