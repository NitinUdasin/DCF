"""
Yahoo Finance data client for Indian stocks.

NSE tickers: {TICKER}.NS  (e.g. "TCS.NS", "RELIANCE.NS")
BSE tickers: {TICKER}.BO  (e.g. "TCS.BO")

Fetches: current price, market cap, beta, shares outstanding, debt, cash.
Beta can be fetched from yfinance info or computed via OLS regression vs Nifty 50.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import yfinance as yf

from dcf.logger import get_logger

logger = get_logger(__name__)


def _nse_ticker(ticker: str) -> str:
    """Ensures ticker has .NS suffix for NSE."""
    ticker = ticker.upper().strip()
    if not ticker.endswith(".NS") and not ticker.endswith(".BO"):
        return f"{ticker}.NS"
    return ticker


def fetch_current_price(ticker: str) -> float:
    """Returns latest closing price in ₹."""
    ns = _nse_ticker(ticker)
    logger.debug("fetch_current_price: %s", ns)
    try:
        t = yf.Ticker(ns)
        price = t.fast_info.last_price
        result = round(float(price), 2) if price else 0.0
        logger.debug("Current price for %s: ₹%.2f", ns, result)
        return result
    except Exception as e:
        logger.warning("fetch_current_price failed for %s: %s", ns, e)
        return 0.0


def fetch_market_cap(ticker: str) -> float:
    """Returns market cap in ₹ Crores."""
    ns = _nse_ticker(ticker)
    logger.debug("fetch_market_cap: %s", ns)
    try:
        t = yf.Ticker(ns)
        mc = t.fast_info.market_cap
        result = round(float(mc) / 1_00_00_000, 2) if mc else 0.0
        logger.debug("Market cap for %s: ₹%.2f Cr", ns, result)
        return result
    except Exception as e:
        logger.warning("fetch_market_cap failed for %s: %s", ns, e)
        return 0.0


def fetch_shares_outstanding(ticker: str) -> float:
    """Returns shares outstanding in Crores."""
    ns = _nse_ticker(ticker)
    logger.debug("fetch_shares_outstanding: %s", ns)
    try:
        t = yf.Ticker(ns)
        shares = t.fast_info.shares
        result = round(float(shares) / 1_00_00_000, 4) if shares else 0.0
        logger.debug("Shares outstanding for %s: %.4f Cr", ns, result)
        return result
    except Exception as e:
        logger.warning("fetch_shares_outstanding failed for %s: %s", ns, e)
        return 0.0


def fetch_beta_from_info(ticker: str) -> float | None:
    """
    Returns beta from yfinance info dict (pre-computed by Yahoo, vs S&P 500).
    May not be accurate for Indian stocks — prefer compute_beta_vs_nifty().
    Returns None if not available.
    """
    ns = _nse_ticker(ticker)
    logger.debug("fetch_beta_from_info: %s", ns)
    try:
        t = yf.Ticker(ns)
        beta = t.info.get("beta")
        result = float(beta) if beta is not None else None
        logger.debug("Beta (Yahoo info) for %s: %s", ns, result)
        return result
    except Exception as e:
        logger.warning("fetch_beta_from_info failed for %s: %s", ns, e)
        return None


def compute_beta_vs_nifty(
    ticker: str,
    benchmark: str = "^NSEI",
    period: str = "3y",
    interval: str = "1mo",
) -> float:
    """
    Computes beta via OLS regression of monthly returns vs Nifty 50.
    β = Cov(stock returns, Nifty returns) / Var(Nifty returns)

    Falls back to 1.0 if insufficient data.
    """
    ns = _nse_ticker(ticker)
    logger.info("compute_beta_vs_nifty: %s vs %s (%s %s)", ns, benchmark, period, interval)
    try:
        stock_data = yf.download(
            ns, period=period, interval=interval,
            progress=False, auto_adjust=True
        )
        nifty_data = yf.download(
            benchmark, period=period, interval=interval,
            progress=False, auto_adjust=True
        )

        if stock_data.empty or nifty_data.empty:
            logger.warning(
                "Insufficient price data for beta computation: stock=%d rows, nifty=%d rows",
                len(stock_data), len(nifty_data),
            )
            return 1.0

        stock_returns = stock_data["Close"].pct_change().dropna()
        nifty_returns = nifty_data["Close"].pct_change().dropna()

        combined = pd.concat([stock_returns, nifty_returns], axis=1).dropna()
        combined.columns = ["stock", "nifty"]

        if len(combined) < 12:
            logger.warning(
                "Only %d overlapping months for beta — need at least 12. Using beta=1.0",
                len(combined),
            )
            return 1.0

        cov_matrix = np.cov(combined["stock"], combined["nifty"])
        beta = cov_matrix[0, 1] / cov_matrix[1, 1]
        result = round(float(beta), 4)
        logger.info("Beta vs Nifty for %s: %.4f (%d months)", ns, result, len(combined))
        return result
    except Exception as e:
        logger.warning("compute_beta_vs_nifty failed for %s: %s — defaulting to 1.0", ns, e)
        return 1.0


def fetch_basic_financials(ticker: str) -> dict:
    """
    Fetches all basic financials needed for DCFInputs in one call.
    Returns a dict with all monetary values in ₹ Crores.

    Keys: market_cap, beta, shares_outstanding, current_price,
          total_debt, cash_and_equivalents, company_name.
    """
    ns_ticker = _nse_ticker(ticker)
    logger.info("fetch_basic_financials: %s", ns_ticker)

    result: dict = {
        "market_cap": 0.0,
        "beta": 1.0,
        "shares_outstanding": 0.0,
        "current_price": 0.0,
        "total_debt": 0.0,
        "cash_and_equivalents": 0.0,
        "company_name": ticker,
        "errors": [],
    }

    t = yf.Ticker(ns_ticker)

    try:
        fast = t.fast_info
        result["current_price"] = round(float(fast.last_price or 0), 2)
        result["market_cap"] = round(float(fast.market_cap or 0) / 1_00_00_000, 2)
        result["shares_outstanding"] = round(float(fast.shares or 0) / 1_00_00_000, 4)
        logger.debug(
            "fast_info OK: price=₹%.2f mc=₹%.0f Cr shares=%.4f Cr",
            result["current_price"], result["market_cap"], result["shares_outstanding"],
        )
    except Exception as e:
        logger.warning("fast_info failed for %s: %s", ns_ticker, e)
        result["errors"].append(f"fast_info: {e}")

    try:
        info = t.info
        result["company_name"] = info.get("longName", ticker)
        yf_beta = info.get("beta")
        if yf_beta:
            result["beta"] = round(float(yf_beta), 4)
        logger.debug(
            "info OK: company=%r beta=%.4f", result["company_name"], result["beta"]
        )
    except Exception as e:
        logger.warning("info fetch failed for %s: %s", ns_ticker, e)
        result["errors"].append(f"info: {e}")

    try:
        bs = t.quarterly_balance_sheet if t.quarterly_balance_sheet is not None else t.balance_sheet
        if bs is not None and not bs.empty:
            latest = bs.iloc[:, 0]

            debt_keys = ["Total Debt", "Long Term Debt", "Short Long Term Debt"]
            for key in debt_keys:
                if key in latest.index:
                    result["total_debt"] = round(float(latest[key] or 0) / 1_00_00_000, 2)
                    logger.debug("Total debt from '%s': ₹%.2f Cr", key, result["total_debt"])
                    break

            cash_keys = [
                "Cash And Cash Equivalents",
                "Cash Cash Equivalents And Short Term Investments",
            ]
            for key in cash_keys:
                if key in latest.index:
                    result["cash_and_equivalents"] = round(
                        float(latest[key] or 0) / 1_00_00_000, 2
                    )
                    logger.debug(
                        "Cash from '%s': ₹%.2f Cr", key, result["cash_and_equivalents"]
                    )
                    break
        else:
            logger.warning("Balance sheet empty or unavailable for %s", ns_ticker)
    except Exception as e:
        logger.warning("balance_sheet fetch failed for %s: %s", ns_ticker, e)
        result["errors"].append(f"balance_sheet: {e}")

    if result["errors"]:
        logger.warning(
            "fetch_basic_financials for %s completed with %d errors: %s",
            ns_ticker, len(result["errors"]), result["errors"],
        )
    else:
        logger.info(
            "fetch_basic_financials OK: %s price=₹%.2f mc=₹%.0f Cr",
            ns_ticker, result["current_price"], result["market_cap"],
        )
    return result


def fetch_price_history(ticker: str, period: str = "1y") -> pd.DataFrame:
    """
    Returns OHLCV DataFrame for the given ticker.
    Index: DatetimeIndex. Columns: Open, High, Low, Close, Volume.
    """
    ns = _nse_ticker(ticker)
    logger.debug("fetch_price_history: %s period=%s", ns, period)
    try:
        df = yf.download(ns, period=period, progress=False, auto_adjust=True)
        logger.debug("Price history for %s: %d rows", ns, len(df))
        return df
    except Exception as e:
        logger.warning("fetch_price_history failed for %s: %s", ns, e)
        return pd.DataFrame()
