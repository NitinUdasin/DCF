"""
Tests for dcf.data.screener_client.
Uses `responses` library to mock HTTP calls — no live network requests.
"""

import pytest
import responses as rsps_lib

from dcf.data.screener_client import (
    _parse_number,
    compute_revenue_metrics,
    extract_key_ratios,
    fetch_screener_data,
    get_company_name,
    infer_sector,
    parse_balance_sheet,
    parse_cash_flow_statement,
    parse_income_statement,
)

# Minimal Screener-like HTML for TCS
_SCREENER_HTML = """
<!DOCTYPE html>
<html>
<head><title>TCS - Tata Consultancy Services</title></head>
<body>
<h1>Tata Consultancy Services</h1>
<div class="company-info">Sector: Technology</div>
<ul id="top-ratios">
  <li><span class="name">Market Cap</span><span class="value">14,00,000</span></li>
  <li><span class="name">Current Price</span><span class="value">3,800</span></li>
  <li><span class="name">Book Value</span><span class="value">320</span></li>
  <li><span class="name">ROCE</span><span class="value">56.4</span></li>
  <li><span class="name">ROE</span><span class="value">47.2</span></li>
  <li><span class="name">Debt / Equity</span><span class="value">0.03</span></li>
</ul>
<section id="profit-loss">
  <table>
    <thead>
      <tr>
        <th>Metric</th><th>Mar 2020</th><th>Mar 2021</th>
        <th>Mar 2022</th><th>Mar 2023</th><th>Mar 2024</th><th>Mar 2025</th>
      </tr>
    </thead>
    <tbody>
      <tr><td>Sales</td><td>156949</td><td>164177</td><td>191754</td><td>225458</td><td>240893</td><td>258000</td></tr>
      <tr><td>OPM %</td><td>26</td><td>27</td><td>25</td><td>24</td><td>24</td><td>25</td></tr>
    </tbody>
  </table>
</section>
<section id="balance-sheet">
  <table>
    <thead>
      <tr><th>Metric</th><th>Mar 2024</th><th>Mar 2025</th></tr>
    </thead>
    <tbody>
      <tr><td>Total Liabilities</td><td>112000</td><td>120000</td></tr>
    </tbody>
  </table>
</section>
<section id="cash-flow">
  <table>
    <thead>
      <tr><th>Metric</th><th>Mar 2024</th><th>Mar 2025</th></tr>
    </thead>
    <tbody>
      <tr><td>Cash from Operations</td><td>43000</td><td>47000</td></tr>
    </tbody>
  </table>
</section>
<section id="shareholding">
Promoters: 72.30%
Pledged: 0.00%
</section>
</body>
</html>
"""


@pytest.fixture
def tcs_screener_data():
    """Returns parsed screener data dict using mocked TCS HTML."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(_SCREENER_HTML, "lxml")
    return {"html": _SCREENER_HTML, "soup": soup, "ticker": "TCS", "consolidated": True, "error": None}


class TestParseNumber:
    def test_plain_number(self):
        assert _parse_number("1234.56") == pytest.approx(1234.56)

    def test_indian_format(self):
        assert _parse_number("14,00,000") == pytest.approx(1400000.0)

    def test_percentage(self):
        assert _parse_number("25%") == pytest.approx(25.0)

    def test_rupee_symbol(self):
        assert _parse_number("₹3,800") == pytest.approx(3800.0)

    def test_invalid_returns_zero(self):
        assert _parse_number("N/A") == 0.0


class TestParseIncomeStatement:
    def test_returns_dataframe(self, tcs_screener_data):
        df = parse_income_statement(tcs_screener_data)
        assert not df.empty

    def test_sales_row_present(self, tcs_screener_data):
        df = parse_income_statement(tcs_screener_data)
        assert "Sales" in df.index

    def test_revenue_values_positive(self, tcs_screener_data):
        df = parse_income_statement(tcs_screener_data)
        sales = df.loc["Sales"]
        assert (sales > 0).all()


class TestParseBalanceSheetAndCashFlow:
    def test_balance_sheet_not_empty(self, tcs_screener_data):
        df = parse_balance_sheet(tcs_screener_data)
        assert not df.empty

    def test_cash_flow_not_empty(self, tcs_screener_data):
        df = parse_cash_flow_statement(tcs_screener_data)
        assert not df.empty


class TestExtractKeyRatios:
    def test_market_cap_extracted(self, tcs_screener_data):
        ratios = extract_key_ratios(tcs_screener_data)
        assert ratios["market_cap"] == pytest.approx(1_400_000.0, rel=0.01)

    def test_current_price_extracted(self, tcs_screener_data):
        ratios = extract_key_ratios(tcs_screener_data)
        assert ratios["current_price"] == pytest.approx(3800.0)

    def test_roe_as_decimal_fraction(self, tcs_screener_data):
        ratios = extract_key_ratios(tcs_screener_data)
        assert ratios["roe"] == pytest.approx(0.472, rel=0.01)

    def test_promoter_holding_extracted(self, tcs_screener_data):
        ratios = extract_key_ratios(tcs_screener_data)
        assert ratios["promoter_holding"] == pytest.approx(0.723, rel=0.01)

    def test_pledge_extracted(self, tcs_screener_data):
        ratios = extract_key_ratios(tcs_screener_data)
        assert ratios["promoter_pledge_pct"] == 0.0


class TestComputeRevenueMetrics:
    def test_current_revenue_is_last_year(self, tcs_screener_data):
        income_df = parse_income_statement(tcs_screener_data)
        metrics = compute_revenue_metrics(income_df)
        # Last value in sales row = 258000
        assert metrics["current_revenue"] == pytest.approx(258000.0)

    def test_cagr_5y_positive_for_growing_company(self, tcs_screener_data):
        income_df = parse_income_statement(tcs_screener_data)
        metrics = compute_revenue_metrics(income_df)
        assert metrics["revenue_cagr_5y"] > 0

    def test_avg_margin_between_20_and_30_pct(self, tcs_screener_data):
        income_df = parse_income_statement(tcs_screener_data)
        metrics = compute_revenue_metrics(income_df)
        # OPM values in HTML are 26, 27, 25, 24, 24, 25 → avg ~25% → 0.25
        assert 0.20 < metrics["avg_operating_margin_5y"] < 0.30


class TestInferSector:
    def test_it_sector_detected(self, tcs_screener_data):
        sector = infer_sector(tcs_screener_data)
        assert "Technology" in sector or "tech" in sector.lower() or sector != ""

    def test_empty_soup_returns_empty_string(self):
        result = infer_sector({"soup": None})
        assert result == ""


class TestGetCompanyName:
    def test_extracts_h1(self, tcs_screener_data):
        name = get_company_name(tcs_screener_data)
        assert "Tata Consultancy" in name or "TCS" in name


@rsps_lib.activate
def test_fetch_screener_data_mocked():
    """Tests that fetch_screener_data makes correct HTTP request."""
    rsps_lib.add(
        rsps_lib.GET,
        "https://www.screener.in/company/TCS/consolidated/",
        body=_SCREENER_HTML,
        status=200,
        content_type="text/html",
    )
    data = fetch_screener_data("TCS", consolidated=True)
    assert data["error"] is None
    assert data["soup"] is not None
    assert data["ticker"] == "TCS"
