"""Main DCF orchestration: run_dcf_valuation() → ValuationResult."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pandas as pd

from dcf.logger import get_logger

if TYPE_CHECKING:
    from dcf.inputs.input_schema import DCFInputs

logger = get_logger(__name__)

# Conversion: ₹ Crores → ₹ (1 Cr = 1,00,00,000)
CRORE = 1_00_00_000


@dataclass
class ValuationResult:
    # Monetary values in ₹ Crores
    enterprise_value: float
    minus_debt: float
    minus_minority_interest: float
    plus_cash: float
    equity_value: float

    # Per-share values in ₹
    intrinsic_value_per_share: float
    current_market_price: float
    margin_of_safety: float        # (IV - CMP) / IV; negative = overvalued

    # Cost of capital
    wacc: float
    stable_wacc: float
    cost_of_equity: float

    # Value decomposition
    pv_fcff_sum: float             # PV of explicit forecast period FCFFs
    terminal_value: float          # undiscounted TV
    pv_terminal_value: float       # PV of TV
    tv_as_pct_of_ev: float         # PV(TV) / EV

    # Supporting data
    projection_df: pd.DataFrame
    pv_fcff_list: list[float]      # PV of each year's FCFF
    tv_description: str
    warnings: list[str] = field(default_factory=list)


def discount_cash_flows(fcff: list[float], wacc: float) -> tuple[list[float], float]:
    """
    Discounts FCFF values to present value.
    PV[t] = FCFF[t] / (1 + wacc)^t   where t starts at 1.
    Returns (pv_list, sum_of_pvs).
    """
    logger.debug("discount_cash_flows: %d cash flows at WACC=%.4f%%", len(fcff), wacc * 100)
    try:
        pv_list = [round(cf / (1 + wacc) ** (t + 1), 2) for t, cf in enumerate(fcff)]
        total = round(sum(pv_list), 2)
        logger.debug("PV of FCFFs: %s  |  Sum=₹%.2f Cr", pv_list, total)
        return pv_list, total
    except Exception:
        logger.exception("discount_cash_flows failed (wacc=%.4f, %d flows)", wacc, len(fcff))
        raise


def compute_enterprise_value(
    pv_fcff_sum: float,
    terminal_value: float,
    stable_wacc: float,
    projection_years: int,
) -> tuple[float, float]:
    """
    EV = PV(explicit FCFFs) + PV(Terminal Value)
    TV is discounted back `projection_years` periods at stable_wacc.
    Returns (enterprise_value, pv_terminal_value).
    """
    logger.debug(
        "compute_enterprise_value: pv_fcff=₹%.2f Cr TV=₹%.2f Cr stable_wacc=%.4f%% years=%d",
        pv_fcff_sum, terminal_value, stable_wacc * 100, projection_years,
    )
    try:
        pv_tv = round(terminal_value / (1 + stable_wacc) ** projection_years, 2)
        ev = round(pv_fcff_sum + pv_tv, 2)
        logger.info(
            "Enterprise Value = ₹%.0f Cr  [PV(FCFF)=₹%.0f Cr + PV(TV)=₹%.0f Cr]",
            ev, pv_fcff_sum, pv_tv,
        )
        return ev, pv_tv
    except Exception:
        logger.exception("compute_enterprise_value failed")
        raise


def compute_equity_value(
    enterprise_value: float,
    market_value_debt: float,
    cash_and_equivalents: float,
    minority_interest: float,
) -> float:
    """
    Equity Value = EV − Debt − Minority Interest + Cash
    All values in ₹ Crores.
    """
    try:
        equity_value = round(
            enterprise_value - market_value_debt - minority_interest + cash_and_equivalents, 2
        )
        logger.info(
            "Equity Value = ₹%.0f Cr  [EV=₹%.0f − Debt=₹%.0f − MI=₹%.0f + Cash=₹%.0f]",
            equity_value, enterprise_value, market_value_debt,
            minority_interest, cash_and_equivalents,
        )
        return equity_value
    except Exception:
        logger.exception("compute_equity_value failed")
        raise


def compute_intrinsic_value_per_share(equity_value: float, shares_outstanding: float) -> float:
    """
    Converts equity value from ₹ Crores to ₹ per share.
    equity_value in ₹ Crores, shares_outstanding in Crores.
    IV/share = (equity_value × CRORE) / (shares_outstanding × CRORE) = equity_value / shares_outstanding
    """
    try:
        if shares_outstanding <= 0:
            logger.warning(
                "shares_outstanding=%.4f is not positive — returning IV/share = 0", shares_outstanding
            )
            return 0.0
        iv = round(equity_value / shares_outstanding, 2)
        logger.info("Intrinsic Value = ₹%.2f / share", iv)
        return iv
    except Exception:
        logger.exception(
            "compute_intrinsic_value_per_share failed (equity=%.2f, shares=%.4f)",
            equity_value, shares_outstanding,
        )
        raise


def compute_margin_of_safety(intrinsic_value: float, market_price: float) -> float:
    """
    MoS = (IV − CMP) / IV
    Positive: undervalued. Negative: overvalued.
    """
    try:
        if intrinsic_value <= 0:
            logger.warning(
                "intrinsic_value=%.2f is not positive — MoS set to -100%%", intrinsic_value
            )
            return -1.0
        mos = round((intrinsic_value - market_price) / intrinsic_value, 4)
        logger.info(
            "Margin of Safety = %.2f%%  [IV=₹%.2f vs CMP=₹%.2f]",
            mos * 100, intrinsic_value, market_price,
        )
        return mos
    except Exception:
        logger.exception(
            "compute_margin_of_safety failed (iv=%.2f, cmp=%.2f)", intrinsic_value, market_price
        )
        raise


def run_dcf_valuation(inputs: DCFInputs) -> ValuationResult:
    """
    Main orchestration function. Runs the complete DCF pipeline.

    Pipeline:
      1. validate_inputs → collect warnings
      2. compute_cost_of_equity + compute_wacc (growth phase)
      3. compute_stable_phase_wacc (terminal phase, beta=1.0)
      4. build_projection_table
      5. compute_terminal_value
      6. discount_cash_flows
      7. compute_enterprise_value
      8. compute_equity_value
      9. compute_intrinsic_value_per_share + margin_of_safety
     10. Return ValuationResult
    """
    from dcf.engine.cost_of_capital import (
        compute_cost_of_equity,
        compute_stable_phase_wacc,
        compute_wacc,
    )
    from dcf.engine.projection import build_projection_table
    from dcf.engine.terminal_value import compute_terminal_value
    from dcf.inputs.validators import validate_inputs, validate_wacc_vs_growth

    logger.info(
        "=== run_dcf_valuation START: %s (%s) revenue=₹%.0f Cr ===",
        inputs.ticker, inputs.financial_year, inputs.current_revenue,
    )
    try:
        # Step 1: validate inputs
        warnings = validate_inputs(inputs)
        if warnings:
            for w in warnings:
                logger.warning("Validation: %s", w)

        # Step 2: cost of capital (growth phase)
        coe = compute_cost_of_equity(inputs.risk_free_rate, inputs.beta, inputs.equity_risk_premium)
        wacc = compute_wacc(
            cost_of_equity=coe,
            cost_of_debt=inputs.cost_of_debt,
            tax_rate=inputs.tax_rate,
            market_value_equity=inputs.market_value_equity,
            market_value_debt=inputs.market_value_debt,
        )
        logger.info("Growth-phase: CoE=%.4f%%  WACC=%.4f%%", coe * 100, wacc * 100)

        # Step 3: stable phase WACC (beta → 1.0)
        stable_wacc = compute_stable_phase_wacc(inputs)
        logger.info("Stable-phase WACC=%.4f%%", stable_wacc * 100)

        # Post-WACC validation
        wacc_warnings = validate_wacc_vs_growth(stable_wacc, inputs.stable_growth_rate)
        warnings += wacc_warnings
        if wacc_warnings:
            for w in wacc_warnings:
                logger.warning("WACC validation: %s", w)

        # Step 4: projection table
        projection_df = build_projection_table(inputs)

        # Step 5: terminal value
        tv, tv_description = compute_terminal_value(inputs, projection_df, stable_wacc)
        logger.info("Terminal Value: %s", tv_description)

        # Step 6: discount FCFFs
        fcff_list = projection_df["FCFF"].tolist()
        pv_fcff_list, pv_fcff_sum = discount_cash_flows(fcff_list, wacc)
        logger.info("PV of explicit FCFFs = ₹%.0f Cr", pv_fcff_sum)

        # Step 7: enterprise value
        ev, pv_tv = compute_enterprise_value(pv_fcff_sum, tv, stable_wacc, inputs.projection_years)

        # Step 8: equity value
        equity_value = compute_equity_value(
            ev, inputs.market_value_debt, inputs.cash_and_equivalents, inputs.minority_interest
        )

        # Step 9: per-share metrics
        iv_per_share = compute_intrinsic_value_per_share(equity_value, inputs.shares_outstanding)
        mos = compute_margin_of_safety(iv_per_share, inputs.current_market_price)

        tv_pct = round(pv_tv / ev, 4) if ev > 0 else 0.0

        logger.info(
            "=== run_dcf_valuation DONE: %s | IV=₹%.2f | CMP=₹%.2f | MoS=%.2f%% | "
            "TV=%.1f%% of EV ===",
            inputs.ticker, iv_per_share, inputs.current_market_price,
            mos * 100, tv_pct * 100,
        )

        return ValuationResult(
            enterprise_value=ev,
            minus_debt=inputs.market_value_debt,
            minus_minority_interest=inputs.minority_interest,
            plus_cash=inputs.cash_and_equivalents,
            equity_value=equity_value,
            intrinsic_value_per_share=iv_per_share,
            current_market_price=inputs.current_market_price,
            margin_of_safety=mos,
            wacc=wacc,
            stable_wacc=stable_wacc,
            cost_of_equity=coe,
            pv_fcff_sum=pv_fcff_sum,
            terminal_value=tv,
            pv_terminal_value=pv_tv,
            tv_as_pct_of_ev=tv_pct,
            projection_df=projection_df,
            pv_fcff_list=pv_fcff_list,
            tv_description=tv_description,
            warnings=warnings,
        )

    except ValueError:
        logger.error(
            "run_dcf_valuation FAILED (ValueError) for ticker=%s", inputs.ticker, exc_info=True
        )
        raise
    except Exception:
        logger.exception("run_dcf_valuation FAILED unexpectedly for ticker=%s", inputs.ticker)
        raise
