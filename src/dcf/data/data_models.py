"""Pydantic model for validated raw financial data fetched from all data sources."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RawFinancialData(BaseModel):
    """
    Validated container for all fetched raw data before building DCFInputs.
    Monetary values in ₹ Crores. Rates as decimal fractions.
    """

    # ── Identity ──────────────────────────────────────────────────────────────
    ticker: str
    company_name: str
    sector: str = ""
    industry: str = ""
    financial_year: str = ""         # e.g. "FY25"
    is_consolidated: bool = True

    # ── Revenue & margins ─────────────────────────────────────────────────────
    current_revenue: float = 0.0              # Most recent FY revenue (₹ Cr)
    revenue_cagr_3y: float = 0.0              # 3-year revenue CAGR
    revenue_cagr_5y: float = 0.0              # 5-year revenue CAGR
    avg_operating_margin_5y: float = 0.0      # 5-year average EBIT margin
    last_operating_margin: float = 0.0        # Most recent FY EBIT margin

    # ── Capital efficiency (0 = unavailable) ──────────────────────────────────
    sales_to_capital_5y: float = 0.0          # Added revenue ÷ added capital over 5 years
    sales_to_capital_overall: float = 0.0     # Latest revenue ÷ (equity + debt)

    # ── Balance sheet (₹ Cr) ─────────────────────────────────────────────────
    total_debt: float = 0.0
    cash_and_equivalents: float = 0.0
    minority_interest: float = 0.0
    book_value_equity: float = 0.0

    # ── Market data ───────────────────────────────────────────────────────────
    shares_outstanding: float = 0.0          # In Crores
    current_market_price: float = 0.0        # ₹/share
    market_cap: float = 0.0                  # ₹ Cr

    # ── CAPM inputs ───────────────────────────────────────────────────────────
    beta: float = 1.0                         # vs Nifty 50
    beta_source: str = ""                     # How beta was obtained, shown to the user
    risk_free_rate: float = 0.07             # 10-yr G-Sec yield
    equity_risk_premium: float = 0.08        # India ERP

    # ── Qualitative / ratios ──────────────────────────────────────────────────
    promoter_holding: float = 0.0
    promoter_pledge_pct: float = 0.0
    roe: float = 0.0                          # Return on Equity
    roce: float = 0.0                         # Return on Capital Employed
    debt_to_equity: float = 0.0

    # ── Historical FCF (for cyclical averaging) ───────────────────────────────
    fcff_history: list[float] = Field(default_factory=list)   # Last 5–7 years, ₹ Cr
    avg_fcff_5y: float = 0.0

    # ── Metadata ──────────────────────────────────────────────────────────────
    data_sources: list[str] = Field(default_factory=list)    # ["fincrux", "yfinance", "rbi"]
    fetch_timestamp: str = ""                                  # ISO datetime string
    fetch_errors: list[str] = Field(default_factory=list)     # Non-fatal errors during fetch
