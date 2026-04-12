"""Unit tests for dcf.engine.cost_of_capital."""

import pytest

from dcf.engine.cost_of_capital import (
    compute_capital_structure_weights,
    compute_cost_of_equity,
    compute_stable_phase_wacc,
    compute_wacc,
)


class TestComputeCostOfEquity:
    def test_capm_formula(self):
        # rf=7%, beta=1.2, erp=8% → CoE = 7% + 1.2×8% = 16.6%
        coe = compute_cost_of_equity(0.07, 1.2, 0.08)
        assert coe == pytest.approx(0.166, rel=1e-4)

    def test_beta_one_equals_rf_plus_erp(self):
        coe = compute_cost_of_equity(0.07, 1.0, 0.08)
        assert coe == pytest.approx(0.15, rel=1e-4)

    def test_zero_beta(self):
        coe = compute_cost_of_equity(0.07, 0.0, 0.08)
        assert coe == pytest.approx(0.07)


class TestCapitalStructureWeights:
    def test_weights_sum_to_one(self):
        e_w, d_w = compute_capital_structure_weights(800.0, 200.0)
        assert e_w + d_w == pytest.approx(1.0)

    def test_pure_equity(self):
        e_w, d_w = compute_capital_structure_weights(1000.0, 0.0)
        assert e_w == pytest.approx(1.0)
        assert d_w == pytest.approx(0.0)

    def test_correct_proportions(self):
        e_w, d_w = compute_capital_structure_weights(800.0, 200.0)
        assert e_w == pytest.approx(0.8)
        assert d_w == pytest.approx(0.2)

    def test_zero_total_defaults_to_pure_equity(self):
        e_w, d_w = compute_capital_structure_weights(0.0, 0.0)
        assert e_w == 1.0
        assert d_w == 0.0


class TestComputeWacc:
    def test_pure_equity_wacc_equals_coe(self):
        # With no debt, WACC = CoE
        coe = compute_cost_of_equity(0.07, 1.0, 0.08)
        wacc = compute_wacc(coe, 0.08, 0.25, market_value_equity=1000.0, market_value_debt=0.0)
        assert wacc == pytest.approx(coe)

    def test_wacc_lower_than_coe_when_debt_present(self):
        # Debt is cheaper than equity (after tax), so WACC < CoE
        coe = compute_cost_of_equity(0.07, 1.0, 0.08)
        wacc = compute_wacc(coe, 0.08, 0.25, market_value_equity=800.0, market_value_debt=200.0)
        assert wacc < coe

    def test_known_values(self):
        # E=800, D=200, CoE=15%, CoD=8%, tax=25%
        # E_w=0.8, D_w=0.2
        # WACC = 0.8×0.15 + 0.2×0.08×0.75 = 0.12 + 0.012 = 0.132
        wacc = compute_wacc(0.15, 0.08, 0.25, 800.0, 200.0)
        assert wacc == pytest.approx(0.132, rel=1e-4)


class TestStablePhaseWacc:
    def test_stable_uses_beta_one(self, simple_inputs):
        # simple_inputs has beta=1.0, so stable WACC should equal growth WACC
        coe = compute_cost_of_equity(simple_inputs.risk_free_rate, 1.0, simple_inputs.equity_risk_premium)
        expected_wacc = compute_wacc(
            coe, simple_inputs.cost_of_debt, simple_inputs.tax_rate,
            simple_inputs.market_value_equity, simple_inputs.market_value_debt,
        )
        stable = compute_stable_phase_wacc(simple_inputs, stable_beta=1.0)
        assert stable == pytest.approx(expected_wacc)

    def test_high_beta_stock_has_lower_stable_wacc(self, simple_inputs):
        import dataclasses
        high_beta = dataclasses.replace(simple_inputs, beta=1.8)
        growth_wacc = compute_wacc(
            compute_cost_of_equity(high_beta.risk_free_rate, high_beta.beta, high_beta.equity_risk_premium),
            high_beta.cost_of_debt, high_beta.tax_rate,
            high_beta.market_value_equity, high_beta.market_value_debt,
        )
        stable = compute_stable_phase_wacc(high_beta, stable_beta=1.0)
        assert stable < growth_wacc
