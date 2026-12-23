"""Indian-market constraint validators for DCFInputs."""

from __future__ import annotations

from typing import TYPE_CHECKING

from dcf.logger import get_logger

if TYPE_CHECKING:
    from dcf.inputs.input_schema import DCFInputs

logger = get_logger(__name__)

# Sectors where DCF is unreliable — suggest DDM or Excess Return model instead
NBFC_BANKING_SECTORS = {
    "banks", "banking", "nbfc", "financial services", "insurance",
    "private sector bank", "public sector bank", "microfinance",
}

# Cyclical sectors — use average FCF over a full cycle
CYCLICAL_SECTORS = {
    "metals & mining", "metals", "mining", "steel", "aluminium",
    "oil & gas", "crude oil", "commodities", "fertilisers", "chemicals",
    "real estate", "construction", "cement",
    # Yahoo Finance industry names
    "aluminum", "copper", "coal", "building materials", "agricultural inputs",
}

# Hard cap for India terminal growth (nominal GDP growth ceiling)
INDIA_TERMINAL_GROWTH_CAP = 0.07


def validate_inputs(inputs: DCFInputs) -> list[str]:
    """
    Returns a list of warning/error strings. Empty list means no issues found.
    Warnings are prefixed with [WARNING]; errors with [ERROR].
    """
    logger.debug("validate_inputs: ticker=%s", inputs.ticker)
    messages: list[str] = []

    try:
        # ── Hard financial constraints ─────────────────────────────────────────
        if inputs.stable_growth_rate > inputs.risk_free_rate:
            msg = (
                f"[ERROR] Terminal growth rate ({inputs.stable_growth_rate:.1%}) exceeds "
                f"the risk-free rate ({inputs.risk_free_rate:.1%}). "
                "Damodaran constraint: stable growth must not exceed risk-free rate."
            )
            messages.append(msg)
            logger.warning("Validation ERROR for %s: %s", inputs.ticker, msg)

        if inputs.stable_growth_rate > INDIA_TERMINAL_GROWTH_CAP:
            msg = (
                f"[WARNING] Terminal growth rate ({inputs.stable_growth_rate:.1%}) exceeds "
                f"India's long-run nominal GDP growth cap ({INDIA_TERMINAL_GROWTH_CAP:.0%}). "
                "Consider lowering it."
            )
            messages.append(msg)
            logger.warning("Validation WARNING for %s: %s", inputs.ticker, msg)

        # ── Reinvestment method consistency ────────────────────────────────────
        from dcf.inputs.input_schema import ReinvestmentMethod

        if inputs.reinvestment_method == ReinvestmentMethod.REINVESTMENT_RATE:
            if inputs.reinvestment_rate is None:
                msg = "[ERROR] reinvestment_method is REINVESTMENT_RATE but reinvestment_rate is not set."
                messages.append(msg)
                logger.error("Validation ERROR for %s: %s", inputs.ticker, msg)
            elif not (0.0 <= inputs.reinvestment_rate <= 1.0):
                msg = f"[WARNING] reinvestment_rate ({inputs.reinvestment_rate:.1%}) is outside [0%, 100%]."
                messages.append(msg)
                logger.warning("Validation WARNING for %s: %s", inputs.ticker, msg)

        if inputs.reinvestment_method == ReinvestmentMethod.SALES_TO_CAPITAL:
            if inputs.sales_to_capital_ratio is None:
                msg = "[ERROR] reinvestment_method is SALES_TO_CAPITAL but sales_to_capital_ratio is not set."
                messages.append(msg)
                logger.error("Validation ERROR for %s: %s", inputs.ticker, msg)
            elif inputs.sales_to_capital_ratio <= 0:
                msg = "[ERROR] sales_to_capital_ratio must be positive."
                messages.append(msg)
                logger.error("Validation ERROR for %s: %s", inputs.ticker, msg)

        # ── Tax rate range ─────────────────────────────────────────────────────
        if not (0.18 <= inputs.tax_rate <= 0.42):
            msg = f"[WARNING] Tax rate ({inputs.tax_rate:.2%}) is outside the expected Indian range [18%, 42%]."
            messages.append(msg)
            logger.warning("Validation WARNING for %s: %s", inputs.ticker, msg)

        # ── Projection years ───────────────────────────────────────────────────
        if inputs.projection_years not in (5, 10):
            msg = f"[WARNING] projection_years is {inputs.projection_years}. Recommended: 5 or 10."
            messages.append(msg)
            logger.warning("Validation WARNING for %s: %s", inputs.ticker, msg)

        # ── Capital structure ──────────────────────────────────────────────────
        if inputs.market_value_equity <= 0:
            msg = "[ERROR] market_value_equity must be positive."
            messages.append(msg)
            logger.error("Validation ERROR for %s: %s", inputs.ticker, msg)

        if inputs.shares_outstanding <= 0:
            msg = "[ERROR] shares_outstanding must be positive."
            messages.append(msg)
            logger.error("Validation ERROR for %s: %s", inputs.ticker, msg)

        if inputs.current_revenue <= 0:
            msg = "[ERROR] current_revenue must be positive."
            messages.append(msg)
            logger.error("Validation ERROR for %s: %s", inputs.ticker, msg)

        # ── Sector-specific warnings ───────────────────────────────────────────
        sector_lower = inputs.sector.lower()

        if inputs.is_nbfc_or_bank or any(s in sector_lower for s in NBFC_BANKING_SECTORS):
            msg = (
                "[WARNING] Banking/NBFC detected. DCF is not appropriate for financial institutions "
                "due to opaque capital structure. Consider Dividend Discount Model (DDM) or "
                "Excess Return model instead."
            )
            messages.append(msg)
            logger.warning("Sector flag: NBFC/bank for %s (sector=%r)", inputs.ticker, inputs.sector)

        if inputs.is_cyclical or any(s in sector_lower for s in CYCLICAL_SECTORS):
            msg = (
                "[WARNING] Cyclical sector detected. Using last-year FCF may overstate/understate value. "
                "Recommended: use average FCFF over a full business cycle (5–7 years)."
            )
            messages.append(msg)
            logger.warning("Sector flag: cyclical for %s (sector=%r)", inputs.ticker, inputs.sector)

        # ── Promoter pledge ────────────────────────────────────────────────────
        if inputs.promoter_pledge_pct > 0.30:
            msg = (
                f"[WARNING] High promoter pledge ({inputs.promoter_pledge_pct:.1%} > 30%). "
                "This indicates elevated financial risk — pledged shares can be force-sold if stock falls."
            )
            messages.append(msg)
            logger.warning(
                "Promoter pledge: %.1f%% for %s", inputs.promoter_pledge_pct * 100, inputs.ticker
            )

        # ── Exit multiple consistency ──────────────────────────────────────────
        from dcf.inputs.input_schema import TerminalValueMethod

        if inputs.tv_method == TerminalValueMethod.EXIT_MULTIPLE:
            if inputs.exit_ebitda_multiple is None or inputs.exit_ebitda_multiple <= 0:
                msg = "[ERROR] tv_method is EXIT_MULTIPLE but exit_ebitda_multiple is not set or invalid."
                messages.append(msg)
                logger.error("Validation ERROR for %s: %s", inputs.ticker, msg)

    except Exception:
        logger.exception("validate_inputs raised an unexpected error for ticker=%s", inputs.ticker)

    if messages:
        logger.info(
            "validate_inputs for %s: %d issue(s) found", inputs.ticker, len(messages)
        )
    else:
        logger.debug("validate_inputs for %s: no issues", inputs.ticker)

    return messages


def validate_wacc_vs_growth(wacc: float, stable_growth_rate: float) -> list[str]:
    """Separate check called post-WACC computation (not available at input time)."""
    messages: list[str] = []
    try:
        if wacc <= stable_growth_rate:
            msg = (
                f"[ERROR] WACC ({wacc:.2%}) ≤ stable growth rate ({stable_growth_rate:.2%}). "
                "Terminal value denominator becomes zero or negative — valuation is undefined."
            )
            messages.append(msg)
            logger.error("WACC check: %s", msg)
        elif (wacc - stable_growth_rate) < 0.01:
            msg = (
                f"[WARNING] WACC ({wacc:.2%}) is very close to stable growth ({stable_growth_rate:.2%}). "
                "Terminal value will be extremely sensitive to small assumption changes."
            )
            messages.append(msg)
            logger.warning("WACC check: %s", msg)
        else:
            logger.debug(
                "WACC check OK: spread=%.4f%% (wacc=%.4f%% growth=%.4f%%)",
                (wacc - stable_growth_rate) * 100, wacc * 100, stable_growth_rate * 100,
            )
    except Exception:
        logger.exception(
            "validate_wacc_vs_growth failed (wacc=%.4f, growth=%.4f)", wacc, stable_growth_rate
        )
    return messages


def infer_sector_flags(sector: str) -> tuple[bool, bool]:
    """
    Returns (is_nbfc_or_bank, is_cyclical) based on sector string.
    Used to auto-populate flags when building DCFInputs from raw data.
    """
    sector_lower = sector.lower()
    is_bank = any(s in sector_lower for s in NBFC_BANKING_SECTORS)
    is_cyclical = any(s in sector_lower for s in CYCLICAL_SECTORS)
    logger.debug(
        "infer_sector_flags: sector=%r → bank=%s cyclical=%s", sector, is_bank, is_cyclical
    )
    return is_bank, is_cyclical
