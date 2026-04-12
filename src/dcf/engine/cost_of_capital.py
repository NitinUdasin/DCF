"""CAPM-based Cost of Equity and WACC computation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from dcf.logger import get_logger

if TYPE_CHECKING:
    from dcf.inputs.input_schema import DCFInputs

logger = get_logger(__name__)


def compute_cost_of_equity(risk_free_rate: float, beta: float, equity_risk_premium: float) -> float:
    """
    CAPM: CoE = risk_free_rate + beta × equity_risk_premium
    Returns as a decimal fraction (e.g. 0.158 = 15.8%).
    """
    try:
        coe = round(risk_free_rate + beta * equity_risk_premium, 6)
        logger.debug(
            "CoE = %.4f%% + %.4f × %.4f%% = %.4f%%",
            risk_free_rate * 100, beta, equity_risk_premium * 100, coe * 100,
        )
        return coe
    except Exception:
        logger.exception(
            "compute_cost_of_equity failed (rf=%.4f, beta=%.4f, erp=%.4f)",
            risk_free_rate, beta, equity_risk_premium,
        )
        raise


def compute_after_tax_cost_of_debt(cost_of_debt: float, tax_rate: float) -> float:
    """After-tax CoD = cost_of_debt × (1 − tax_rate)"""
    try:
        after_tax = round(cost_of_debt * (1 - tax_rate), 6)
        logger.debug(
            "After-tax CoD = %.4f%% × (1 − %.4f%%) = %.4f%%",
            cost_of_debt * 100, tax_rate * 100, after_tax * 100,
        )
        return after_tax
    except Exception:
        logger.exception(
            "compute_after_tax_cost_of_debt failed (cod=%.4f, tax=%.4f)",
            cost_of_debt, tax_rate,
        )
        raise


def compute_capital_structure_weights(
    market_value_equity: float,
    market_value_debt: float,
) -> tuple[float, float]:
    """
    Returns (equity_weight, debt_weight) where equity_weight + debt_weight = 1.0.
    If both are zero (shouldn't happen), defaults to 100% equity.
    """
    try:
        total = market_value_equity + market_value_debt
        if total == 0:
            logger.warning(
                "Both market_value_equity and market_value_debt are 0 — defaulting to 100%% equity."
            )
            return 1.0, 0.0
        e_weight = round(market_value_equity / total, 6)
        d_weight = round(market_value_debt / total, 6)
        logger.debug(
            "Capital structure: equity=%.2f%% debt=%.2f%% (E=₹%.0f Cr, D=₹%.0f Cr)",
            e_weight * 100, d_weight * 100, market_value_equity, market_value_debt,
        )
        return e_weight, d_weight
    except Exception:
        logger.exception(
            "compute_capital_structure_weights failed (E=%.2f, D=%.2f)",
            market_value_equity, market_value_debt,
        )
        raise


def compute_wacc(
    cost_of_equity: float,
    cost_of_debt: float,
    tax_rate: float,
    market_value_equity: float,
    market_value_debt: float,
) -> float:
    """
    WACC = (E/V × CoE) + (D/V × CoD × (1 − tax_rate))
    Returns as a decimal fraction.
    """
    try:
        e_weight, d_weight = compute_capital_structure_weights(market_value_equity, market_value_debt)
        after_tax_cod = compute_after_tax_cost_of_debt(cost_of_debt, tax_rate)
        wacc = round(e_weight * cost_of_equity + d_weight * after_tax_cod, 6)
        logger.debug(
            "WACC = (%.4f × %.4f%%) + (%.4f × %.4f%%) = %.4f%%",
            e_weight, cost_of_equity * 100,
            d_weight, after_tax_cod * 100,
            wacc * 100,
        )
        return wacc
    except Exception:
        logger.exception("compute_wacc failed")
        raise


def compute_stable_phase_wacc(inputs: DCFInputs, stable_beta: float = 1.0) -> float:
    """
    WACC for the terminal/stable phase.

    Damodaran practice: beta mean-reverts to 1.0 in the stable phase,
    reflecting that mature companies have market-level systematic risk.
    Capital structure weights remain at current values unless overridden.
    """
    logger.debug(
        "Computing stable-phase WACC for %s | stable_beta=%.2f (growth-phase beta=%.2f)",
        inputs.ticker, stable_beta, inputs.beta,
    )
    try:
        stable_coe = compute_cost_of_equity(
            risk_free_rate=inputs.risk_free_rate,
            beta=stable_beta,
            equity_risk_premium=inputs.equity_risk_premium,
        )
        stable_wacc = compute_wacc(
            cost_of_equity=stable_coe,
            cost_of_debt=inputs.cost_of_debt,
            tax_rate=inputs.tax_rate,
            market_value_equity=inputs.market_value_equity,
            market_value_debt=inputs.market_value_debt,
        )
        logger.info(
            "Stable-phase WACC = %.4f%% (beta mean-reverted to %.2f)",
            stable_wacc * 100, stable_beta,
        )
        return stable_wacc
    except Exception:
        logger.exception(
            "compute_stable_phase_wacc failed for ticker=%s", inputs.ticker
        )
        raise
