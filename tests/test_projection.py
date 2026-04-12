"""Unit tests for dcf.engine.projection."""

import pytest

from dcf.engine.projection import (
    build_growth_schedule,
    build_projection_table,
    compute_reinvestment,
    project_ebit,
    project_fcff,
    project_nopat,
    project_revenues,
)
from dcf.inputs.input_schema import ReinvestmentMethod


class TestBuildGrowthSchedule:
    def test_length_matches_projection_years(self):
        schedule = build_growth_schedule(0.20, 0.06, 10)
        assert len(schedule) == 10

    def test_first_value_is_initial_growth(self):
        schedule = build_growth_schedule(0.20, 0.06, 10)
        assert schedule[0] == pytest.approx(0.20)

    def test_last_value_is_stable_growth_linear(self):
        schedule = build_growth_schedule(0.20, 0.06, 10)
        assert schedule[-1] == pytest.approx(0.06, abs=1e-9)

    def test_monotonically_decreasing_linear(self):
        schedule = build_growth_schedule(0.20, 0.06, 10)
        for i in range(len(schedule) - 1):
            assert schedule[i] >= schedule[i + 1]

    def test_single_year(self):
        schedule = build_growth_schedule(0.15, 0.06, 1)
        assert schedule == [0.15]

    def test_exponential_decay_length(self):
        schedule = build_growth_schedule(0.20, 0.06, 10, decay_style="exponential")
        assert len(schedule) == 10


class TestProjectRevenues:
    def test_compounding(self):
        revenues = project_revenues(1000.0, [0.10, 0.10])
        assert revenues[0] == pytest.approx(1100.0, rel=1e-3)
        assert revenues[1] == pytest.approx(1210.0, rel=1e-3)

    def test_zero_growth(self):
        revenues = project_revenues(1000.0, [0.0, 0.0, 0.0])
        assert revenues == [1000.0, 1000.0, 1000.0]


class TestProjectEbitAndNopat:
    def test_ebit_calculation(self):
        ebit = project_ebit([1000.0, 1100.0], 0.20)
        assert ebit == [200.0, 220.0]

    def test_nopat_calculation(self):
        nopat = project_nopat([200.0, 220.0], 0.25)
        assert nopat[0] == pytest.approx(150.0)
        assert nopat[1] == pytest.approx(165.0)


class TestComputeReinvestment:
    def test_reinvestment_rate_method(self):
        revenues = [1100.0, 1210.0]
        nopat = [165.0, 181.5]
        reinvestment = compute_reinvestment(
            revenues=revenues,
            nopat=nopat,
            method=ReinvestmentMethod.REINVESTMENT_RATE,
            reinvestment_rate=0.30,
            sales_to_capital_ratio=None,
            prior_revenue=1000.0,
        )
        assert reinvestment[0] == pytest.approx(165.0 * 0.30, rel=1e-3)
        assert reinvestment[1] == pytest.approx(181.5 * 0.30, rel=1e-3)

    def test_sales_to_capital_method(self):
        revenues = [1100.0, 1210.0]
        nopat = [165.0, 181.5]
        reinvestment = compute_reinvestment(
            revenues=revenues,
            nopat=nopat,
            method=ReinvestmentMethod.SALES_TO_CAPITAL,
            reinvestment_rate=None,
            sales_to_capital_ratio=2.5,
            prior_revenue=1000.0,
        )
        # ΔRevenue[0] = 1100 - 1000 = 100; reinvestment = 100/2.5 = 40
        assert reinvestment[0] == pytest.approx(40.0)
        # ΔRevenue[1] = 1210 - 1100 = 110; reinvestment = 110/2.5 = 44
        assert reinvestment[1] == pytest.approx(44.0)


class TestProjectFcff:
    def test_fcff_calculation(self):
        fcff = project_fcff([150.0, 165.0], [45.0, 49.5])
        assert fcff[0] == pytest.approx(105.0)
        assert fcff[1] == pytest.approx(115.5)


class TestBuildProjectionTable:
    def test_shape(self, simple_inputs):
        df = build_projection_table(simple_inputs)
        assert len(df) == simple_inputs.projection_years

    def test_columns_present(self, simple_inputs):
        df = build_projection_table(simple_inputs)
        expected_cols = {"Year", "FY_Label", "Revenue", "Growth_Rate", "EBIT", "EBIT_Margin", "NOPAT", "Reinvestment", "FCFF"}
        assert expected_cols.issubset(set(df.columns))

    def test_revenue_grows(self, simple_inputs):
        df = build_projection_table(simple_inputs)
        assert df["Revenue"].iloc[0] > simple_inputs.current_revenue

    def test_fy_label_format(self, simple_inputs):
        df = build_projection_table(simple_inputs)
        assert df["FY_Label"].iloc[0] == "FY26"
