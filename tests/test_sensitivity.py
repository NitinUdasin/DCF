"""Unit tests for dcf.engine.sensitivity."""


from dcf.engine.sensitivity import (
    build_bear_scenario,
    build_bull_scenario,
    build_sensitivity_table,
    get_default_sensitivity_ranges,
    run_scenarios,
)


class TestBuildBearBullScenarios:
    def test_bear_has_lower_growth(self, simple_inputs):
        bear = build_bear_scenario(simple_inputs)
        assert bear.revenue_growth_rate < simple_inputs.revenue_growth_rate

    def test_bear_has_lower_margin(self, simple_inputs):
        bear = build_bear_scenario(simple_inputs)
        assert bear.operating_margin < simple_inputs.operating_margin

    def test_bear_has_higher_beta(self, simple_inputs):
        bear = build_bear_scenario(simple_inputs)
        assert bear.beta > simple_inputs.beta

    def test_bull_has_higher_growth(self, simple_inputs):
        bull = build_bull_scenario(simple_inputs)
        assert bull.revenue_growth_rate > simple_inputs.revenue_growth_rate

    def test_base_inputs_not_mutated(self, simple_inputs):
        original_growth = simple_inputs.revenue_growth_rate
        build_bear_scenario(simple_inputs)
        build_bull_scenario(simple_inputs)
        assert simple_inputs.revenue_growth_rate == original_growth


class TestRunScenarios:
    def test_returns_three_scenarios(self, simple_inputs):
        scenarios = run_scenarios(simple_inputs)
        assert len(scenarios) == 3

    def test_scenario_names(self, simple_inputs):
        scenarios = run_scenarios(simple_inputs)
        names = [s.name for s in scenarios]
        assert names == ["Bear", "Base", "Bull"]

    def test_bear_iv_lower_than_base(self, simple_inputs):
        scenarios = run_scenarios(simple_inputs)
        bear_iv = scenarios[0].result.intrinsic_value_per_share
        base_iv = scenarios[1].result.intrinsic_value_per_share
        assert bear_iv < base_iv

    def test_bull_iv_higher_than_base(self, simple_inputs):
        scenarios = run_scenarios(simple_inputs)
        base_iv = scenarios[1].result.intrinsic_value_per_share
        bull_iv = scenarios[2].result.intrinsic_value_per_share
        assert bull_iv > base_iv


class TestBuildSensitivityTable:
    def test_table_shape(self, simple_inputs):
        wacc_vals = [0.10, 0.11, 0.12, 0.13, 0.14]
        growth_vals = [0.04, 0.05, 0.06]
        df = build_sensitivity_table(simple_inputs, "wacc", wacc_vals, "stable_growth_rate", growth_vals)
        assert df.shape == (5, 3)

    def test_higher_stable_growth_gives_higher_iv(self, simple_inputs):
        wacc_vals = [0.12]
        growth_vals = [0.04, 0.05, 0.06]
        df = build_sensitivity_table(simple_inputs, "wacc", wacc_vals, "stable_growth_rate", growth_vals)
        row = df.iloc[0]
        assert row.iloc[0] < row.iloc[1] < row.iloc[2]

    def test_all_cells_positive_for_valid_inputs(self, simple_inputs):
        wacc_vals = [0.10, 0.12, 0.14]
        growth_vals = [0.04, 0.05]
        df = build_sensitivity_table(simple_inputs, "wacc", wacc_vals, "stable_growth_rate", growth_vals)
        assert (df > 0).all().all()


class TestDefaultSensitivityRanges:
    def test_returns_wacc_and_growth_keys(self):
        ranges = get_default_sensitivity_ranges(0.12, 0.06)
        assert "wacc" in ranges
        assert "stable_growth_rate" in ranges

    def test_growth_values_below_min_wacc(self):
        ranges = get_default_sensitivity_ranges(0.12, 0.06)
        min_wacc = min(ranges["wacc"])
        for g in ranges["stable_growth_rate"]:
            assert g < min_wacc - 0.01
