"""Unit and integration tests for dcf.engine.valuation."""

import time

import pytest

from dcf.engine.valuation import (
    compute_equity_value,
    compute_intrinsic_value_per_share,
    compute_margin_of_safety,
    discount_cash_flows,
    run_dcf_valuation,
)


class TestDiscountCashFlows:
    def test_single_cashflow(self):
        # PV of 121 at year 1 with WACC 10% = 121/1.1 = 110
        pv_list, pv_sum = discount_cash_flows([121.0], 0.10)
        assert pv_list[0] == pytest.approx(110.0, rel=1e-3)
        assert pv_sum == pytest.approx(110.0, rel=1e-3)

    def test_discounting_reduces_value(self):
        fcff = [100.0] * 10
        _, pv_sum = discount_cash_flows(fcff, 0.12)
        assert pv_sum < sum(fcff)

    def test_zero_wacc_equals_sum(self):
        fcff = [100.0, 200.0, 300.0]
        _, pv_sum = discount_cash_flows(fcff, 0.0)
        assert pv_sum == pytest.approx(600.0)


class TestComputeEquityValue:
    def test_basic_bridge(self):
        # EV=1000, Debt=200, MI=50, Cash=100 → Equity=850
        eq = compute_equity_value(1000.0, 200.0, 100.0, 50.0)
        assert eq == pytest.approx(850.0)

    def test_no_debt_or_mi(self):
        eq = compute_equity_value(1000.0, 0.0, 100.0, 0.0)
        assert eq == pytest.approx(1100.0)

    def test_negative_equity_possible_when_debt_heavy(self):
        eq = compute_equity_value(500.0, 1000.0, 0.0, 0.0)
        assert eq < 0


class TestComputeIntrinsicValuePerShare:
    def test_basic_conversion(self):
        # Equity = 10,000 Cr, shares = 10 Cr → IV/share = 1000 ₹
        iv = compute_intrinsic_value_per_share(10_000.0, 10.0)
        assert iv == pytest.approx(1000.0)

    def test_zero_shares_returns_zero(self):
        assert compute_intrinsic_value_per_share(1000.0, 0.0) == 0.0


class TestComputeMarginOfSafety:
    def test_undervalued(self):
        # IV=1000, CMP=800 → MoS = (1000-800)/1000 = 20%
        mos = compute_margin_of_safety(1000.0, 800.0)
        assert mos == pytest.approx(0.20)

    def test_overvalued(self):
        mos = compute_margin_of_safety(800.0, 1000.0)
        assert mos < 0

    def test_fairly_valued(self):
        mos = compute_margin_of_safety(1000.0, 1000.0)
        assert mos == pytest.approx(0.0)

    def test_zero_intrinsic_value(self):
        assert compute_margin_of_safety(0.0, 500.0) == -1.0


class TestRunDcfValuation:
    def test_returns_valuation_result(self, simple_inputs):
        from dcf.engine.valuation import ValuationResult
        result = run_dcf_valuation(simple_inputs)
        assert isinstance(result, ValuationResult)

    def test_ev_positive(self, simple_inputs):
        result = run_dcf_valuation(simple_inputs)
        assert result.enterprise_value > 0

    def test_equity_value_components_balance(self, simple_inputs):
        result = run_dcf_valuation(simple_inputs)
        expected = (
            result.enterprise_value
            - result.minus_debt
            - result.minus_minority_interest
            + result.plus_cash
        )
        assert result.equity_value == pytest.approx(expected, rel=1e-4)

    def test_projection_df_correct_rows(self, simple_inputs):
        result = run_dcf_valuation(simple_inputs)
        assert len(result.projection_df) == simple_inputs.projection_years

    def test_pv_sum_plus_pv_tv_equals_ev(self, simple_inputs):
        result = run_dcf_valuation(simple_inputs)
        assert result.pv_fcff_sum + result.pv_terminal_value == pytest.approx(result.enterprise_value, rel=1e-4)

    def test_nbfc_warning_present(self, hdfc_bank_inputs):
        result = run_dcf_valuation(hdfc_bank_inputs)
        assert any("Banking/NBFC" in w for w in result.warnings)

    def test_tcs_intrinsic_value_in_reasonable_range(self, tcs_inputs):
        result = run_dcf_valuation(tcs_inputs)
        # IV/share should be in a plausible range (₹1,000–₹10,000) for TCS
        assert 500 < result.intrinsic_value_per_share < 20_000

    def test_completes_under_one_second(self, simple_inputs):
        start = time.perf_counter()
        run_dcf_valuation(simple_inputs)
        elapsed = time.perf_counter() - start
        assert elapsed < 1.0, f"DCF took {elapsed:.3f}s — exceeds 1-second budget"
