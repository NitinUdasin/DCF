"""Terminal value computation — Perpetual Growth Model and Exit Multiple method."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

from dcf.logger import get_logger

if TYPE_CHECKING:
    from dcf.inputs.input_schema import DCFInputs

logger = get_logger(__name__)

# Minimum spread between WACC and growth to avoid near-zero denominator
MIN_WACC_GROWTH_SPREAD = 0.005


def _compute_terminal_reinvestment_rate(stable_growth: float, roic_stable: float) -> float:
    """
    Damodaran approach: terminal reinvestment rate = stable_growth / ROIC_stable.
    This ensures terminal FCFF is internally consistent with assumed growth.
    """
    logger.debug(
        "_compute_terminal_reinvestment_rate: stable_growth=%.4f%% ROIC=%.4f%%",
        stable_growth * 100, roic_stable * 100,
    )
    try:
        if roic_stable <= 0:
            logger.warning(
                "ROIC_stable=%.4f is non-positive — terminal reinvestment rate set to 0.",
                roic_stable,
            )
            return 0.0
        rate = stable_growth / roic_stable
        clamped = max(0.0, min(rate, 0.99))
        if clamped != rate:
            logger.warning(
                "Terminal reinvestment rate %.4f clamped to %.4f", rate, clamped
            )
        return clamped
    except Exception:
        logger.exception(
            "_compute_terminal_reinvestment_rate failed (growth=%.4f, roic=%.4f)",
            stable_growth, roic_stable,
        )
        raise


def compute_terminal_fcff(
    stable_nopat: float,
    stable_growth: float,
    roic_stable: float,
) -> float:
    """
    Terminal year FCFF using Damodaran's consistent reinvestment approach.
    Terminal FCFF = stable_NOPAT × (1 − stable_growth / ROIC_stable)
    """
    logger.debug(
        "compute_terminal_fcff: stable_NOPAT=₹%.2f Cr stable_growth=%.4f%% ROIC=%.4f%%",
        stable_nopat, stable_growth * 100, roic_stable * 100,
    )
    try:
        reinv_rate = _compute_terminal_reinvestment_rate(stable_growth, roic_stable)
        terminal_fcff = round(stable_nopat * (1 - reinv_rate), 2)
        logger.debug(
            "Terminal FCFF = ₹%.2f Cr (reinv_rate=%.4f%%)",
            terminal_fcff, reinv_rate * 100,
        )
        return terminal_fcff
    except Exception:
        logger.exception(
            "compute_terminal_fcff failed (stable_nopat=%.2f, growth=%.4f, roic=%.4f)",
            stable_nopat, stable_growth, roic_stable,
        )
        raise


def terminal_value_perpetual_growth(
    terminal_fcff: float,
    stable_wacc: float,
    stable_growth_rate: float,
) -> float:
    """
    Gordon Growth Model: TV = terminal_fcff / (stable_wacc − stable_growth_rate)
    Raises ValueError if the spread is too small (prevents nonsensical valuations).
    """
    logger.debug(
        "terminal_value_perpetual_growth: FCFF=₹%.2f Cr WACC=%.4f%% g=%.4f%%",
        terminal_fcff, stable_wacc * 100, stable_growth_rate * 100,
    )
    try:
        spread = stable_wacc - stable_growth_rate
        if spread < MIN_WACC_GROWTH_SPREAD:
            msg = (
                f"WACC ({stable_wacc:.2%}) minus stable growth ({stable_growth_rate:.2%}) = "
                f"{spread:.2%} is dangerously small. Increase WACC or decrease stable growth."
            )
            logger.error("terminal_value_perpetual_growth: %s", msg)
            raise ValueError(msg)
        tv = round(terminal_fcff / spread, 2)
        logger.info(
            "Terminal Value (PGM) = ₹%.0f Cr  [FCFF=₹%.2f / spread=%.4f%%]",
            tv, terminal_fcff, spread * 100,
        )
        return tv
    except ValueError:
        raise
    except Exception:
        logger.exception(
            "terminal_value_perpetual_growth failed (fcff=%.2f, wacc=%.4f, g=%.4f)",
            terminal_fcff, stable_wacc, stable_growth_rate,
        )
        raise


def terminal_value_exit_multiple(year_n_ebitda: float, exit_multiple: float) -> float:
    """
    Exit Multiple method: TV = EBITDA_year_N × exit_multiple
    EBITDA proxy: EBIT (NOPAT / (1 - tax_rate)) — caller should pass pre-tax EBIT.
    """
    logger.debug(
        "terminal_value_exit_multiple: EBIT=₹%.2f Cr × %.1fx", year_n_ebitda, exit_multiple
    )
    try:
        if exit_multiple <= 0:
            msg = f"exit_multiple must be positive, got {exit_multiple}"
            logger.error("terminal_value_exit_multiple: %s", msg)
            raise ValueError(msg)
        tv = round(year_n_ebitda * exit_multiple, 2)
        logger.info(
            "Terminal Value (Exit Multiple) = ₹%.0f Cr  [EBIT=₹%.2f × %.1fx]",
            tv, year_n_ebitda, exit_multiple,
        )
        return tv
    except ValueError:
        raise
    except Exception:
        logger.exception(
            "terminal_value_exit_multiple failed (ebitda=%.2f, multiple=%.2f)",
            year_n_ebitda, exit_multiple,
        )
        raise


def compute_terminal_value(
    inputs: DCFInputs,
    projection_df: pd.DataFrame,
    stable_wacc: float,
) -> tuple[float, str]:
    """
    Dispatcher: routes to the appropriate TV method based on inputs.tv_method.

    For PERPETUAL_GROWTH:
      - Derives terminal NOPAT from last projected year's NOPAT grown at stable_growth_rate
      - Uses Damodaran's ROIC-consistent reinvestment to compute terminal FCFF
      - ROIC_stable estimated as: last_year_NOPAT / (last_year_Revenue / sales_to_capital)
        or a sector-average 15% if Sales-to-Capital is not available.

    Returns (terminal_value_in_crores, method_description_string).
    """
    from dcf.inputs.input_schema import ReinvestmentMethod, TerminalValueMethod

    logger.info(
        "compute_terminal_value: method=%s stable_wacc=%.4f%% stable_growth=%.4f%%",
        inputs.tv_method, stable_wacc * 100, inputs.stable_growth_rate * 100,
    )
    try:
        last_row = projection_df.iloc[-1]
        last_nopat = last_row["NOPAT"]
        last_revenue = last_row["Revenue"]

        # Year N+1 stable NOPAT
        stable_nopat = last_nopat * (1 + inputs.stable_growth_rate)
        logger.debug(
            "Last-year NOPAT=₹%.2f Cr → stable NOPAT=₹%.2f Cr (grown at %.4f%%)",
            last_nopat, stable_nopat, inputs.stable_growth_rate * 100,
        )

        if inputs.tv_method == TerminalValueMethod.PERPETUAL_GROWTH:
            # Estimate ROIC for stable phase
            if (
                inputs.reinvestment_method == ReinvestmentMethod.SALES_TO_CAPITAL
                and inputs.sales_to_capital_ratio
            ):
                invested_capital = last_revenue / inputs.sales_to_capital_ratio
                roic_stable = last_nopat / invested_capital if invested_capital > 0 else 0.15
                logger.debug(
                    "ROIC_stable from S2C: invested_capital=₹%.2f Cr ROIC=%.4f%%",
                    invested_capital, roic_stable * 100,
                )
            else:
                roic_stable = 0.15  # conservative sector-average fallback
                logger.debug("ROIC_stable defaulting to sector-average 15%%")

            terminal_fcff = compute_terminal_fcff(stable_nopat, inputs.stable_growth_rate, roic_stable)
            tv = terminal_value_perpetual_growth(terminal_fcff, stable_wacc, inputs.stable_growth_rate)
            desc = (
                f"Perpetual Growth Model: TV = ₹{terminal_fcff:,.0f} Cr / "
                f"({stable_wacc:.2%} − {inputs.stable_growth_rate:.2%}) = ₹{tv:,.0f} Cr"
            )
            return tv, desc

        else:  # EXIT_MULTIPLE
            last_ebit = last_row["EBIT"]
            if not inputs.exit_ebitda_multiple:
                msg = "EXIT_MULTIPLE tv_method requires exit_ebitda_multiple to be set."
                logger.error("compute_terminal_value: %s", msg)
                raise ValueError(msg)
            tv = terminal_value_exit_multiple(last_ebit, inputs.exit_ebitda_multiple)
            desc = (
                f"Exit Multiple: TV = ₹{last_ebit:,.0f} Cr EBIT × "
                f"{inputs.exit_ebitda_multiple}x = ₹{tv:,.0f} Cr"
            )
            return tv, desc

    except ValueError:
        raise
    except Exception:
        logger.exception(
            "compute_terminal_value failed for ticker=%s, method=%s",
            inputs.ticker, inputs.tv_method,
        )
        raise
