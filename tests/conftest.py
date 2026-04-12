"""Shared test fixtures for DCF valuation tests."""

import pytest

from dcf.inputs.input_schema import DCFInputs, ReinvestmentMethod, TerminalValueMethod


@pytest.fixture
def tcs_inputs() -> DCFInputs:
    """
    Realistic fixture for TCS — large-cap Indian IT company.
    Values approximate FY25 actuals; used for integration tests.
    All monetary values in ₹ Crores.
    """
    return DCFInputs(
        ticker="TCS",
        company_name="Tata Consultancy Services",
        financial_year="FY25",
        use_consolidated=True,
        # Revenue & margin
        current_revenue=240_000.0,      # ₹2,40,000 Cr (approx FY25)
        revenue_growth_rate=0.12,       # 12% Year 1
        stable_growth_rate=0.06,        # 6% terminal
        operating_margin=0.24,          # 24% EBIT margin
        tax_rate=0.2517,                # New tax regime
        # Reinvestment
        reinvestment_method=ReinvestmentMethod.SALES_TO_CAPITAL,
        sales_to_capital_ratio=3.5,     # ₹3.5 revenue per ₹1 invested capital
        # Capital structure
        market_value_equity=1_400_000.0,  # ~₹14 lakh Cr market cap
        market_value_debt=5_000.0,        # minimal debt
        cost_of_debt=0.075,
        cash_and_equivalents=55_000.0,
        minority_interest=0.0,
        # CAPM
        risk_free_rate=0.07,
        equity_risk_premium=0.08,
        beta=0.85,
        # Shares
        shares_outstanding=364.0,        # 364 Cr shares
        current_market_price=3_800.0,    # ₹3,800/share approx
        # Settings
        projection_years=10,
        tv_method=TerminalValueMethod.PERPETUAL_GROWTH,
        # Sector
        sector="Technology",
        promoter_pledge_pct=0.0,
        is_cyclical=False,
        is_nbfc_or_bank=False,
    )


@pytest.fixture
def reliance_inputs() -> DCFInputs:
    """Fixture for Reliance Industries — conglomerate, capital-heavy."""
    return DCFInputs(
        ticker="RELIANCE",
        company_name="Reliance Industries",
        financial_year="FY25",
        use_consolidated=True,
        current_revenue=900_000.0,
        revenue_growth_rate=0.10,
        stable_growth_rate=0.06,
        operating_margin=0.12,
        tax_rate=0.2517,
        reinvestment_method=ReinvestmentMethod.SALES_TO_CAPITAL,
        sales_to_capital_ratio=1.2,
        market_value_equity=2_000_000.0,
        market_value_debt=350_000.0,
        cost_of_debt=0.075,
        cash_and_equivalents=180_000.0,
        minority_interest=25_000.0,
        risk_free_rate=0.07,
        equity_risk_premium=0.08,
        beta=1.0,
        shares_outstanding=676.0,
        current_market_price=2_950.0,
        projection_years=10,
        tv_method=TerminalValueMethod.PERPETUAL_GROWTH,
        sector="Energy",
        promoter_pledge_pct=0.0,
        is_cyclical=False,
        is_nbfc_or_bank=False,
    )


@pytest.fixture
def simple_inputs() -> DCFInputs:
    """
    Minimal inputs with round numbers — easy to verify by hand.
    Revenue ₹1,000 Cr, 10% growth → stable 5%, 20% margin, 25% tax, WACC ~12%.
    """
    return DCFInputs(
        ticker="TEST",
        company_name="Test Company",
        financial_year="FY25",
        use_consolidated=False,
        current_revenue=1_000.0,
        revenue_growth_rate=0.10,
        stable_growth_rate=0.05,
        operating_margin=0.20,
        tax_rate=0.25,
        reinvestment_method=ReinvestmentMethod.REINVESTMENT_RATE,
        reinvestment_rate=0.30,
        market_value_equity=8_000.0,
        market_value_debt=2_000.0,
        cost_of_debt=0.08,
        cash_and_equivalents=500.0,
        minority_interest=0.0,
        risk_free_rate=0.07,
        equity_risk_premium=0.08,
        beta=1.0,
        shares_outstanding=10.0,         # 10 Cr shares
        current_market_price=800.0,      # ₹800/share → market cap ₹8,000 Cr
        projection_years=10,
        tv_method=TerminalValueMethod.PERPETUAL_GROWTH,
        sector="Consumer",
        promoter_pledge_pct=0.0,
        is_cyclical=False,
        is_nbfc_or_bank=False,
    )


@pytest.fixture
def hdfc_bank_inputs() -> DCFInputs:
    """HDFC Bank fixture — should trigger NBFC/banking warning."""
    return DCFInputs(
        ticker="HDFCBANK",
        company_name="HDFC Bank",
        financial_year="FY25",
        use_consolidated=True,
        current_revenue=180_000.0,
        revenue_growth_rate=0.15,
        stable_growth_rate=0.06,
        operating_margin=0.30,
        tax_rate=0.2517,
        reinvestment_method=ReinvestmentMethod.REINVESTMENT_RATE,
        reinvestment_rate=0.40,
        market_value_equity=1_200_000.0,
        market_value_debt=1_500_000.0,   # high leverage typical for banks
        cost_of_debt=0.055,
        cash_and_equivalents=200_000.0,
        minority_interest=0.0,
        risk_free_rate=0.07,
        equity_risk_premium=0.08,
        beta=1.1,
        shares_outstanding=760.0,
        current_market_price=1_550.0,
        projection_years=10,
        tv_method=TerminalValueMethod.PERPETUAL_GROWTH,
        sector="Private Sector Bank",
        promoter_pledge_pct=0.0,
        is_cyclical=False,
        is_nbfc_or_bank=True,
    )
