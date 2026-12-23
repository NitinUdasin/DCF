"""
Tests for dcf.data.yfinance_client.
Uses pytest-mock to mock yfinance Ticker calls — no live network requests.
"""

import numpy as np
import pandas as pd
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
    @pytest.fixture
    def prices(self, mocker):
        """Serves the given weekly returns as price histories."""
        def serve(stock_returns, nifty_returns):
            def history(returns):
                dates = pd.date_range(end="2026-12-21", periods=len(returns) + 1, freq="W-MON")
                closes = 100 * np.cumprod(1 + np.concatenate([[0.0], returns]))
                return pd.DataFrame({"Close": closes}, index=dates)

            frames = {"TCS.NS": history(stock_returns), "^NSEI": history(nifty_returns)}

            def ticker(symbol):
                mock = mocker.MagicMock()
                mock.history.return_value = frames[symbol]
                mock.info = {"longName": "TCS Ltd", "beta": 0.07}
                return mock

            mocker.patch("dcf.data.yfinance_client.yf.Ticker", side_effect=ticker)
        return serve

    def test_recovers_a_known_beta(self, prices):
        rng = np.random.default_rng(1)
        nifty = rng.normal(0.002, 0.02, 260)
        prices(0.001 + 1.3 * nifty + rng.normal(0, 0.01, 260), nifty)
        beta = compute_beta_vs_nifty("TCS")
        assert beta.weeks == 260
        assert 0 < beta.std_error < 0.05
        assert beta.value == pytest.approx(1.3, abs=3 * beta.std_error)

    def test_recent_listing_uses_the_weeks_it_has(self, prices):
        nifty = np.random.default_rng(1).normal(0, 0.02, 260)
        prices(0.8 * nifty[-60:], nifty)
        beta = compute_beta_vs_nifty("TCS")
        assert beta.weeks == 60
        assert beta.value == pytest.approx(0.8)

    def test_none_with_under_a_year_of_prices(self, prices):
        nifty = np.random.default_rng(1).normal(0, 0.02, 260)
        prices(nifty[-40:], nifty)
        assert compute_beta_vs_nifty("TCS") is None

    def test_none_without_prices(self, mocker):
        mock = mocker.patch("dcf.data.yfinance_client.yf.Ticker")
        mock.return_value.history.return_value = pd.DataFrame()
        assert compute_beta_vs_nifty("TCS") is None

    def test_financials_use_it_instead_of_yahoos_beta(self, prices):
        nifty = np.random.default_rng(1).normal(0, 0.02, 260)
        prices(1.1 * nifty, nifty)
        result = fetch_basic_financials("TCS")
        assert result["beta"] == pytest.approx(1.1)
        assert "260 weekly returns" in result["beta_source"]

    def test_financials_fall_back_to_the_market_average(self, prices):
        nifty = np.random.default_rng(1).normal(0, 0.02, 260)
        prices(nifty[-10:], nifty)
        result = fetch_basic_financials("TCS")
        assert result["beta"] == 1.0
        assert "could not be calculated" in result["beta_source"]
