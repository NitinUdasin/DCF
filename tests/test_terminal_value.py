"""Unit tests for dcf.engine.terminal_value."""

import pytest

from dcf.engine.terminal_value import (
    compute_terminal_fcff,
    terminal_value_exit_multiple,
    terminal_value_perpetual_growth,
)


class TestTerminalValuePerpetualGrowth:
    def test_basic_formula(self):
        # TV = 100 / (0.12 - 0.06) = 100 / 0.06 = 1666.67
        tv = terminal_value_perpetual_growth(100.0, 0.12, 0.06)
        assert tv == pytest.approx(1666.67, rel=1e-3)

    def test_smaller_spread_gives_larger_tv(self):
        tv_small = terminal_value_perpetual_growth(100.0, 0.12, 0.06)
        tv_large = terminal_value_perpetual_growth(100.0, 0.15, 0.06)
        assert tv_small > tv_large

    def test_raises_when_spread_too_small(self):
        with pytest.raises(ValueError, match="dangerously small"):
            terminal_value_perpetual_growth(100.0, 0.07, 0.069)

    def test_raises_when_growth_exceeds_wacc(self):
        with pytest.raises(ValueError):
            terminal_value_perpetual_growth(100.0, 0.06, 0.07)


class TestTerminalValueExitMultiple:
    def test_basic_formula(self):
        # TV = 100 × 12 = 1200
        tv = terminal_value_exit_multiple(100.0, 12.0)
        assert tv == pytest.approx(1200.0)

    def test_raises_on_zero_multiple(self):
        with pytest.raises(ValueError):
            terminal_value_exit_multiple(100.0, 0.0)

    def test_raises_on_negative_multiple(self):
        with pytest.raises(ValueError):
            terminal_value_exit_multiple(100.0, -5.0)


class TestComputeTerminalFcff:
    def test_high_roic_low_reinvestment(self):
        # stable_growth=6%, ROIC=30% → reinv_rate = 6/30 = 20%
        # terminal FCFF = 100 × (1 - 0.20) = 80
        tfcff = compute_terminal_fcff(stable_nopat=100.0, stable_growth=0.06, roic_stable=0.30)
        assert tfcff == pytest.approx(80.0)

    def test_zero_roic_returns_full_nopat(self):
        # If ROIC is 0, reinvestment_rate clamps to 0
        tfcff = compute_terminal_fcff(stable_nopat=100.0, stable_growth=0.06, roic_stable=0.0)
        assert tfcff == pytest.approx(100.0)

    def test_growth_equals_roic_clamps_reinvestment_to_99pct(self):
        # stable_growth=10%, ROIC=10% → reinv_rate would be 100%, clamped to 99%
        # terminal FCFF = 100 × (1 - 0.99) = 1.0
        tfcff = compute_terminal_fcff(stable_nopat=100.0, stable_growth=0.10, roic_stable=0.10)
        assert tfcff == pytest.approx(1.0, abs=1e-2)
