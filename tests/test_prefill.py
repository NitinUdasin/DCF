"""Tests for dcf.inputs.prefill."""

import pytest

from dcf.data.data_models import RawFinancialData
from dcf.inputs.prefill import starting_growth, starting_margin, starting_sales_to_capital


def _raw(**figures):
    return RawFinancialData(ticker="X", company_name="X", **figures)


def test_ai_suggestion_wins():
    raw = _raw(revenue_cagr_5y=0.08, avg_operating_margin_5y=0.10)
    assert starting_growth({"revenue_growth_rate": 0.12}, raw) == (0.12, "AI suggestion")
    assert starting_margin({"operating_margin": 11}, raw) == (pytest.approx(0.11), "AI suggestion")


@pytest.mark.parametrize(
    "suggestions", [{}, {"revenue_growth_rate": None, "operating_margin": None}]
)
def test_company_history_without_ai(suggestions):
    raw = _raw(revenue_cagr_3y=-0.02, revenue_cagr_5y=0.08, avg_operating_margin_5y=0.10)
    assert starting_growth(suggestions, raw)[0] == 0.08
    assert starting_margin(suggestions, raw)[0] == 0.10


def test_three_year_growth_when_five_is_missing():
    value, source = starting_growth({}, _raw(revenue_cagr_3y=0.05))
    assert value == 0.05
    assert "3-year" in source


def test_growth_above_100_percent_is_not_read_as_a_percent_number():
    assert starting_growth({}, _raw(revenue_cagr_5y=1.5))[0] == 1.5


def test_loss_making_company_keeps_its_negative_margin():
    assert starting_margin({}, _raw(avg_operating_margin_5y=-0.3))[0] == -0.3


@pytest.mark.parametrize("raw", [None, _raw()])
def test_generic_default_is_labelled(raw):
    assert starting_growth({}, raw)[0] == 0.15
    assert starting_margin({}, raw)[0] == 0.18
    assert "generic" in starting_growth({}, raw)[1]
    assert "generic" in starting_margin({}, raw)[1]


@pytest.mark.parametrize("figures, value, source", [
    ({"sales_to_capital_5y": 1.3, "sales_to_capital_overall": 0.9}, 1.3, "5-year"),
    ({"sales_to_capital_overall": 0.9}, 0.9, "overall"),
    ({"sales_to_capital_5y": 6.86}, 5.0, "6.86"),
    ({"sales_to_capital_overall": 0.05}, 0.2, "0.05"),
    ({}, 2.5, "generic"),
])
def test_sales_to_capital(figures, value, source):
    actual, text = starting_sales_to_capital(_raw(**figures))
    assert actual == value
    assert source in text
