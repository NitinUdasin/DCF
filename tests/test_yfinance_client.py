"""
Tests for dcf.data.yfinance_client.
Uses pytest-mock to mock yfinance Ticker calls — no live network requests.
"""

import pytest

from dcf.data.yfinance_client import (
    _nse_ticker,
    compute_beta_vs_nifty,
    fetch_basic_financials,
    fetch_current_price,
    fetch_market_cap,
    fetch_shares_outstanding,
)


class TestNseTicker:
    def test_adds_ns_suffix(self):
        assert _nse_ticker("TCS") == "TCS.NS"

    def test_preserves_existing_ns(self):
        assert _nse_ticker("TCS.NS") == "TCS.NS"

    def test_preserves_bo_suffix(self):
        assert _nse_ticker("TCS.BO") == "TCS.BO"

    def test_uppercases(self):
        assert _nse_ticker("tcs") == "TCS.NS"


class TestFetchCurrentPrice:
    def test_returns_float(self, mocker):
        mock_ticker = mocker.MagicMock()
        mock_ticker.fast_info.last_price = 3800.5
        mocker.patch("dcf.data.yfinance_client.yf.Ticker", return_value=mock_ticker)
        price = fetch_current_price("TCS")
        assert isinstance(price, float)
        assert price == pytest.approx(3800.5)

    def test_returns_zero_on_exception(self, mocker):
        mock_ticker = mocker.MagicMock()
        mock_ticker.fast_info.last_price = None
        mocker.patch("dcf.data.yfinance_client.yf.Ticker", return_value=mock_ticker)
        price = fetch_current_price("TCS")
        assert price == 0.0


class TestFetchMarketCap:
    def test_converts_to_crores(self, mocker):
        mock_ticker = mocker.MagicMock()
        # 14 lakh Cr = 14,000,000 Cr = 14,000,000 × 1,00,00,000 ₹
        mock_ticker.fast_info.market_cap = 14_000_000 * 1_00_00_000
        mocker.patch("dcf.data.yfinance_client.yf.Ticker", return_value=mock_ticker)
        mc = fetch_market_cap("TCS")
        assert mc == pytest.approx(14_000_000.0, rel=0.01)


class TestFetchSharesOutstanding:
    def test_converts_to_crores(self, mocker):
        mock_ticker = mocker.MagicMock()
        # 364 Cr shares = 364 × 1,00,00,000
        mock_ticker.fast_info.shares = 364 * 1_00_00_000
        mocker.patch("dcf.data.yfinance_client.yf.Ticker", return_value=mock_ticker)
        shares = fetch_shares_outstanding("TCS")
        assert shares == pytest.approx(364.0, rel=0.01)


class TestFetchBasicFinancials:
    def test_all_keys_present(self, mocker):
        mock_ticker = mocker.MagicMock()
        mock_ticker.fast_info.last_price = 3800.0
        mock_ticker.fast_info.market_cap = 14_000_000 * 1_00_00_000
        mock_ticker.fast_info.shares = 364 * 1_00_00_000
        mock_ticker.info = {"longName": "Tata Consultancy Services", "beta": 0.85}
        mock_ticker.quarterly_balance_sheet = None
        mock_ticker.balance_sheet = None
        mocker.patch("dcf.data.yfinance_client.yf.Ticker", return_value=mock_ticker)

        result = fetch_basic_financials("TCS")
        required_keys = {"market_cap", "beta", "shares_outstanding", "current_price",
                         "total_debt", "cash_and_equivalents", "company_name", "errors"}
        assert required_keys.issubset(set(result.keys()))

    def test_company_name_populated(self, mocker):
        mock_ticker = mocker.MagicMock()
        mock_ticker.fast_info.last_price = 3800.0
        mock_ticker.fast_info.market_cap = 14_000_000 * 1_00_00_000
        mock_ticker.fast_info.shares = 364 * 1_00_00_000
        mock_ticker.info = {"longName": "Tata Consultancy Services", "beta": 0.85}
        mock_ticker.quarterly_balance_sheet = None
        mock_ticker.balance_sheet = None
        mocker.patch("dcf.data.yfinance_client.yf.Ticker", return_value=mock_ticker)

        result = fetch_basic_financials("TCS")
        assert result["company_name"] == "Tata Consultancy Services"


class TestComputeBetaVsNifty:
    def test_returns_float(self, mocker):
        import numpy as np
        import pandas as pd

        # Create synthetic 36 months of returns
        dates = pd.date_range("2022-01-01", periods=36, freq="ME")
        stock_prices = pd.DataFrame({"Close": np.cumprod(1 + np.random.normal(0.01, 0.05, 36))}, index=dates)
        nifty_prices = pd.DataFrame({"Close": np.cumprod(1 + np.random.normal(0.008, 0.04, 36))}, index=dates)

        mocker.patch("dcf.data.yfinance_client.yf.download", side_effect=[stock_prices, nifty_prices])
        beta = compute_beta_vs_nifty("TCS", period="3y")
        assert isinstance(beta, float)
        assert -5.0 < beta < 10.0   # reasonable range

    def test_returns_one_on_empty_data(self, mocker):
        import pandas as pd
        mocker.patch("dcf.data.yfinance_client.yf.download", return_value=pd.DataFrame())
        beta = compute_beta_vs_nifty("TCS", period="3y")
        assert beta == 1.0
