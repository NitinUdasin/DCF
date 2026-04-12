"""Revenue, EBIT, NOPAT, and FCFF projection engine."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import pandas as pd

from dcf.logger import get_logger

if TYPE_CHECKING:
    from dcf.inputs.input_schema import DCFInputs, ReinvestmentMethod

logger = get_logger(__name__)


def build_growth_schedule(
    initial_growth: float,
    stable_growth: float,
    projection_years: int,
    decay_style: str = "linear",
) -> list[float]:
    """
    Returns a list of length `projection_years` with growth rates decaying
    from `initial_growth` toward `stable_growth`.

    decay_style "linear": uniform step-down each year.
    decay_style "exponential": geometric decay toward stable growth.
    """
    logger.debug(
        "build_growth_schedule: initial=%.2f%% stable=%.2f%% years=%d style=%s",
        initial_growth * 100, stable_growth * 100, projection_years, decay_style,
    )
    try:
        if projection_years == 1:
            return [initial_growth]

        if decay_style == "linear":
            step = (initial_growth - stable_growth) / (projection_years - 1)
            schedule = [initial_growth - step * i for i in range(projection_years)]
        else:
            # exponential: ratio applied each period so that year N = stable_growth
            if initial_growth > 0:
                ratio = (stable_growth / initial_growth) ** (1 / (projection_years - 1))
            else:
                ratio = 1.0
            schedule = [initial_growth * (ratio ** i) for i in range(projection_years)]

        logger.debug("Growth schedule: %s", [f"{g:.2%}" for g in schedule])
        return schedule
    except Exception:
        logger.exception(
            "build_growth_schedule failed (initial=%.4f, stable=%.4f, years=%d). "
            "Returning flat schedule at stable growth.",
            initial_growth, stable_growth, projection_years,
        )
        return [stable_growth] * projection_years


def project_revenues(current_revenue: float, growth_schedule: list[float]) -> list[float]:
    """
    Returns projected revenues for each forecast year.
    Revenue[t] = Revenue[t-1] × (1 + growth[t])
    """
    logger.debug(
        "project_revenues: base=%.2f Cr, %d years", current_revenue, len(growth_schedule)
    )
    try:
        revenues: list[float] = []
        prev = current_revenue
        for g in growth_schedule:
            rev = prev * (1 + g)
            revenues.append(round(rev, 2))
            prev = rev
        logger.debug("Projected revenues (₹ Cr): %s", revenues)
        return revenues
    except Exception:
        logger.exception("project_revenues failed for base=%.2f", current_revenue)
        raise


def project_ebit(revenues: list[float], operating_margin: float) -> list[float]:
    """EBIT[t] = Revenue[t] × operating_margin"""
    logger.debug("project_ebit: margin=%.2f%%", operating_margin * 100)
    try:
        ebit = [round(r * operating_margin, 2) for r in revenues]
        logger.debug("Projected EBIT (₹ Cr): %s", ebit)
        return ebit
    except Exception:
        logger.exception("project_ebit failed for margin=%.4f", operating_margin)
        raise


def project_nopat(ebit: list[float], tax_rate: float) -> list[float]:
    """NOPAT[t] = EBIT[t] × (1 − tax_rate)"""
    logger.debug("project_nopat: tax_rate=%.2f%%", tax_rate * 100)
    try:
        nopat = [round(e * (1 - tax_rate), 2) for e in ebit]
        logger.debug("Projected NOPAT (₹ Cr): %s", nopat)
        return nopat
    except Exception:
        logger.exception("project_nopat failed for tax_rate=%.4f", tax_rate)
        raise


def compute_reinvestment(
    revenues: list[float],
    nopat: list[float],
    method: ReinvestmentMethod,
    reinvestment_rate: Optional[float],
    sales_to_capital_ratio: Optional[float],
    prior_revenue: float,
) -> list[float]:
    """
    Returns reinvestment amounts per year in ₹ Crores.

    REINVESTMENT_RATE method: Reinvestment[t] = NOPAT[t] × reinvestment_rate
    SALES_TO_CAPITAL method:  Reinvestment[t] = ΔRevenue[t] / sales_to_capital_ratio
                               ΔRevenue[0] = revenues[0] − prior_revenue
    """
    from dcf.inputs.input_schema import ReinvestmentMethod as RM

    logger.debug(
        "compute_reinvestment: method=%s rate=%s s2c=%s",
        method, reinvestment_rate, sales_to_capital_ratio,
    )
    try:
        reinvestment: list[float] = []
        all_revenues = [prior_revenue] + revenues

        for t, nopat_t in enumerate(nopat):
            if method == RM.REINVESTMENT_RATE:
                if reinvestment_rate is None:
                    raise ValueError("reinvestment_rate is None but method is REINVESTMENT_RATE")
                r = nopat_t * reinvestment_rate
            else:
                if sales_to_capital_ratio is None or sales_to_capital_ratio <= 0:
                    raise ValueError(
                        f"sales_to_capital_ratio={sales_to_capital_ratio} is invalid "
                        "for SALES_TO_CAPITAL method"
                    )
                delta_rev = all_revenues[t + 1] - all_revenues[t]
                r = delta_rev / sales_to_capital_ratio
            reinvestment.append(round(r, 2))

        logger.debug("Computed reinvestment (₹ Cr): %s", reinvestment)
        return reinvestment
    except Exception:
        logger.exception("compute_reinvestment failed for method=%s", method)
        raise


def project_fcff(nopat: list[float], reinvestment: list[float]) -> list[float]:
    """FCFF[t] = NOPAT[t] − Reinvestment[t]"""
    try:
        fcff = [round(n - r, 2) for n, r in zip(nopat, reinvestment)]
        logger.debug("Projected FCFF (₹ Cr): %s", fcff)
        return fcff
    except Exception:
        logger.exception("project_fcff failed")
        raise


def build_projection_table(inputs: DCFInputs) -> pd.DataFrame:
    """
    Orchestrates all projection functions and returns a single DataFrame.

    Columns:
        Year, FY_Label, Revenue, Growth_Rate, EBIT, EBIT_Margin,
        NOPAT, Reinvestment, FCFF
    All monetary values in ₹ Crores, rounded to 2 dp.
    """
    logger.info(
        "Building projection table for %s | revenue=₹%.0f Cr | growth=%.1f%%→%.1f%% | "
        "margin=%.1f%% | years=%d",
        inputs.ticker,
        inputs.current_revenue,
        inputs.revenue_growth_rate * 100,
        inputs.stable_growth_rate * 100,
        inputs.operating_margin * 100,
        inputs.projection_years,
    )
    try:
        growth_schedule = build_growth_schedule(
            initial_growth=inputs.revenue_growth_rate,
            stable_growth=inputs.stable_growth_rate,
            projection_years=inputs.projection_years,
        )
        revenues = project_revenues(inputs.current_revenue, growth_schedule)
        ebit = project_ebit(revenues, inputs.operating_margin)
        nopat = project_nopat(ebit, inputs.tax_rate)
        reinvestment = compute_reinvestment(
            revenues=revenues,
            nopat=nopat,
            method=inputs.reinvestment_method,
            reinvestment_rate=inputs.reinvestment_rate,
            sales_to_capital_ratio=inputs.sales_to_capital_ratio,
            prior_revenue=inputs.current_revenue,
        )
        fcff = project_fcff(nopat, reinvestment)

        # Parse base FY year for labelling (e.g. "FY25" → 25)
        try:
            base_yr = int(inputs.financial_year.replace("FY", "").replace("fy", ""))
        except ValueError:
            logger.warning(
                "Cannot parse financial_year=%r — defaulting to year labels FY01..FYnn",
                inputs.financial_year,
            )
            base_yr = 0

        rows = []
        for t in range(inputs.projection_years):
            rows.append({
                "Year": t + 1,
                "FY_Label": f"FY{base_yr + t + 1:02d}",
                "Revenue": revenues[t],
                "Growth_Rate": round(growth_schedule[t], 4),
                "EBIT": ebit[t],
                "EBIT_Margin": round(inputs.operating_margin, 4),
                "NOPAT": nopat[t],
                "Reinvestment": reinvestment[t],
                "FCFF": fcff[t],
            })

        df = pd.DataFrame(rows)
        logger.info(
            "Projection table built: %d rows | final-year Revenue=₹%.0f Cr, FCFF=₹%.0f Cr",
            len(df), df["Revenue"].iloc[-1], df["FCFF"].iloc[-1],
        )
        return df

    except Exception:
        logger.exception(
            "build_projection_table failed for ticker=%s", inputs.ticker
        )
        raise
