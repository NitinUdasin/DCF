"""Central data contract for DCF valuation. Everything flows through DCFInputs."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ReinvestmentMethod(Enum):
    REINVESTMENT_RATE = "reinvestment_rate"
    SALES_TO_CAPITAL = "sales_to_capital"


class TerminalValueMethod(Enum):
    PERPETUAL_GROWTH = "perpetual_growth"
    EXIT_MULTIPLE = "exit_multiple"


class TaxRegime(Enum):
    NEW = 0.2517     # 22% base + 7% surcharge + 4% cess
    OLD = 0.34944    # 30% base + 12% surcharge + 4% cess
    CUSTOM = 0.0     # use custom tax_rate field


@dataclass
class DCFInputs:
    # ── Company identity ──────────────────────────────────────────────────────
    ticker: str
    company_name: str
    financial_year: str           # e.g. "FY25"
    use_consolidated: bool = True

    # ── Revenue & margin (₹ Crores) ───────────────────────────────────────────
    current_revenue: float = 0.0          # TTM or last FY revenue
    revenue_growth_rate: float = 0.15     # Year 1 explicit growth (e.g. 0.15 = 15%)
    stable_growth_rate: float = 0.06      # Terminal growth — must be ≤ risk_free_rate
    operating_margin: float = 0.18        # EBIT% (e.g. 0.18 = 18%)
    tax_rate: float = 0.2517              # Effective tax rate

    # ── Reinvestment ──────────────────────────────────────────────────────────
    reinvestment_method: ReinvestmentMethod = ReinvestmentMethod.SALES_TO_CAPITAL
    reinvestment_rate: Optional[float] = None        # fraction of NOPAT reinvested
    sales_to_capital_ratio: Optional[float] = None   # revenue / invested capital

    # ── Capital structure (₹ Crores) ──────────────────────────────────────────
    market_value_equity: float = 0.0      # Market cap
    market_value_debt: float = 0.0        # Total interest-bearing debt
    cost_of_debt: float = 0.08            # Pre-tax cost of debt
    cash_and_equivalents: float = 0.0    # Cash + liquid investments
    minority_interest: float = 0.0        # Minority interest (consolidated only)

    # ── CAPM inputs ───────────────────────────────────────────────────────────
    risk_free_rate: float = 0.07          # 10-yr G-Sec yield
    equity_risk_premium: float = 0.08     # India ERP (Damodaran)
    beta: float = 1.0                     # Levered beta vs Nifty 50

    # ── Shares & price ────────────────────────────────────────────────────────
    shares_outstanding: float = 0.0       # In Crores (e.g. 50.0 = 50 Cr shares)
    current_market_price: float = 0.0    # ₹ per share

    # ── Projection settings ───────────────────────────────────────────────────
    projection_years: int = 10            # 5 or 10

    # ── Terminal value ────────────────────────────────────────────────────────
    tv_method: TerminalValueMethod = TerminalValueMethod.PERPETUAL_GROWTH
    exit_ebitda_multiple: Optional[float] = None   # used if EXIT_MULTIPLE

    # ── Qualitative / sector flags ────────────────────────────────────────────
    sector: str = ""
    promoter_pledge_pct: float = 0.0      # e.g. 0.35 = 35% pledged
    is_cyclical: bool = False
    is_nbfc_or_bank: bool = False

    # ── Internal metadata ─────────────────────────────────────────────────────
    data_sources: list = field(default_factory=list)   # ["screener", "yfinance", "rbi"]
