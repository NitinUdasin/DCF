"""Two-variable sensitivity analysis and Bear/Base/Bull scenario runner."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd

from dcf.logger import get_logger

if TYPE_CHECKING:
    from dcf.engine.valuation import ValuationResult
    from dcf.inputs.input_schema import DCFInputs

logger = get_logger(__name__)

# Supported variable names for sensitivity analysis
SENSITIVITY_VARIABLES = {
    "wacc",
    "stable_growth_rate",
    "operating_margin",
    "beta",
    "revenue_growth_rate",
}


@dataclass
class ScenarioResult:
    name: str                     # "Bear" | "Base" | "Bull"
    inputs: DCFInputs
    result: ValuationResult


def _override_inputs(base: DCFInputs, overrides: dict) -> DCFInputs:
    """
    Returns a new DCFInputs with fields overridden.
    For 'wacc' override: adjusts beta so that the computed WACC matches the target.
    All other fields are passed directly to dataclasses.replace().
    """
    logger.debug("_override_inputs: %s", overrides)
    try:
        if "wacc" in overrides:
            target_wacc = overrides.pop("wacc")
            from dcf.engine.cost_of_capital import compute_capital_structure_weights
            e_w, d_w = compute_capital_structure_weights(
                base.market_value_equity, base.market_value_debt
            )
            after_tax_cod = base.cost_of_debt * (1 - base.tax_rate)
            if e_w > 0:
                target_coe = (target_wacc - d_w * after_tax_cod) / e_w
                new_beta = (target_coe - base.risk_free_rate) / base.equity_risk_premium
                overrides["beta"] = max(0.1, round(new_beta, 4))
                logger.debug(
                    "WACC override %.4f%% → back-solved beta=%.4f",
                    target_wacc * 100, overrides["beta"],
                )

        return dataclasses.replace(base, **overrides)
    except Exception:
        logger.exception("_override_inputs failed for overrides=%s", overrides)
        raise


def build_sensitivity_table(
    inputs: DCFInputs,
    variable_1_name: str,
    variable_1_values: list[float],
    variable_2_name: str,
    variable_2_values: list[float],
    output_metric: str = "intrinsic_value_per_share",
) -> pd.DataFrame:
    """
    Runs DCF for every combination of variable_1 × variable_2.

    Returns a DataFrame where:
      - Row index = variable_1 values (e.g. WACC)
      - Column headers = variable_2 values (e.g. stable growth)
      - Cell values = output_metric (IV/share or margin_of_safety)

    output_metric options: "intrinsic_value_per_share", "margin_of_safety"
    """
    from dcf.engine.valuation import run_dcf_valuation

    total_runs = len(variable_1_values) * len(variable_2_values)
    logger.info(
        "build_sensitivity_table: %s × %s | metric=%s | %d runs",
        variable_1_name, variable_2_name, output_metric, total_runs,
    )

    data: dict[float, dict[float, float]] = {}
    errors = 0

    for v1 in variable_1_values:
        row: dict[float, float] = {}
        for v2 in variable_2_values:
            overrides = {variable_1_name: v1, variable_2_name: v2}
            try:
                modified = _override_inputs(inputs, overrides)
                result = run_dcf_valuation(modified)
                row[v2] = getattr(result, output_metric)
            except (ValueError, ZeroDivisionError) as e:
                logger.debug(
                    "Sensitivity cell (%s=%.4f, %s=%.4f) → NaN: %s",
                    variable_1_name, v1, variable_2_name, v2, e,
                )
                row[v2] = float("nan")
                errors += 1
            except Exception:
                logger.exception(
                    "Unexpected error at sensitivity cell (%s=%.4f, %s=%.4f)",
                    variable_1_name, v1, variable_2_name, v2,
                )
                row[v2] = float("nan")
                errors += 1
        data[v1] = row

    df = pd.DataFrame(data).T
    df.index.name = variable_1_name
    df.columns.name = variable_2_name

    if errors:
        logger.warning(
            "build_sensitivity_table: %d/%d cells returned NaN (invalid parameter combinations)",
            errors, total_runs,
        )
    logger.info("build_sensitivity_table complete: %dx%d table", df.shape[0], df.shape[1])
    return df.round(2)


def build_bear_scenario(base: DCFInputs) -> DCFInputs:
    """
    Conservative bear case:
      - Revenue growth Year 1 × 0.7
      - Operating margin × 0.9
      - Beta × 1.2 (higher risk perceived by market)
    """
    try:
        bear = dataclasses.replace(
            base,
            revenue_growth_rate=round(base.revenue_growth_rate * 0.7, 4),
            operating_margin=round(base.operating_margin * 0.9, 4),
            beta=round(base.beta * 1.2, 4),
        )
        logger.debug(
            "Bear scenario: growth=%.4f%% margin=%.4f%% beta=%.4f",
            bear.revenue_growth_rate * 100, bear.operating_margin * 100, bear.beta,
        )
        return bear
    except Exception:
        logger.exception("build_bear_scenario failed")
        raise


def build_bull_scenario(base: DCFInputs) -> DCFInputs:
    """
    Optimistic bull case:
      - Revenue growth Year 1 × 1.3
      - Operating margin × 1.1
      - Beta × 0.9 (lower risk)
    """
    try:
        bull = dataclasses.replace(
            base,
            revenue_growth_rate=round(base.revenue_growth_rate * 1.3, 4),
            operating_margin=round(base.operating_margin * 1.1, 4),
            beta=round(base.beta * 0.9, 4),
        )
        logger.debug(
            "Bull scenario: growth=%.4f%% margin=%.4f%% beta=%.4f",
            bull.revenue_growth_rate * 100, bull.operating_margin * 100, bull.beta,
        )
        return bull
    except Exception:
        logger.exception("build_bull_scenario failed")
        raise


def run_scenarios(base_inputs: DCFInputs) -> list[ScenarioResult]:
    """
    Runs Bear, Base, and Bull scenarios. Returns all three ValuationResults.
    Base inputs are never mutated.
    """
    from dcf.engine.valuation import run_dcf_valuation

    logger.info("run_scenarios for ticker=%s", base_inputs.ticker)
    scenarios = [
        ("Bear", build_bear_scenario(base_inputs)),
        ("Base", base_inputs),
        ("Bull", build_bull_scenario(base_inputs)),
    ]

    results: list[ScenarioResult] = []
    for name, inp in scenarios:
        try:
            result = run_dcf_valuation(inp)
            results.append(ScenarioResult(name=name, inputs=inp, result=result))
            logger.info(
                "Scenario %s: IV=₹%.2f MoS=%.2f%%", name,
                result.intrinsic_value_per_share,
                result.margin_of_safety * 100,
            )
        except Exception as e:
            logger.error("Scenario %s failed for %s: %s", name, base_inputs.ticker, e, exc_info=True)
            # Skip failed scenario rather than crashing the whole run
            continue

    logger.info("run_scenarios complete: %d/%d scenarios succeeded", len(results), len(scenarios))
    return results


def get_default_sensitivity_ranges(
    wacc: float,
    stable_growth: float,
    steps: int = 5,
) -> dict[str, list[float]]:
    """
    Returns sensible ±(steps//2) step ranges around current WACC and stable growth.
    Ensures stable_growth values stay ≤ wacc − 0.01.
    """
    logger.debug(
        "get_default_sensitivity_ranges: wacc=%.4f%% growth=%.4f%% steps=%d",
        wacc * 100, stable_growth * 100, steps,
    )
    try:
        wacc_step = 0.01
        growth_step = 0.005

        wacc_center = round(wacc, 2)
        growth_center = round(stable_growth, 3)

        wacc_values = [round(wacc_center + wacc_step * (i - steps // 2), 4) for i in range(steps)]
        growth_values = [round(growth_center + growth_step * (i - steps // 2), 4) for i in range(steps)]

        # Safety: filter growth values that would violate wacc − growth spread
        min_wacc = min(wacc_values)
        growth_values = [g for g in growth_values if g < min_wacc - 0.01]

        logger.debug(
            "Sensitivity ranges: wacc=%s growth=%s",
            [f"{v:.2%}" for v in wacc_values],
            [f"{v:.2%}" for v in growth_values],
        )
        return {"wacc": wacc_values, "stable_growth_rate": growth_values}
    except Exception:
        logger.exception("get_default_sensitivity_ranges failed")
        raise
