"""
Fetches live 10-year G-Sec yield from public sources as the Indian risk-free rate.
Caches result for 24 hours to avoid hammering public APIs.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

from dcf.logger import get_logger

logger = get_logger(__name__)

# ── Constants ────────────────────────────────────────────────────────────────

INDIA_ERP_DEFAULT = 0.08          # India Equity Risk Premium (Damodaran Jan 2025)
GSEC_FALLBACK_YIELD = 0.07        # Fallback if live fetch fails
CACHE_TTL_SECONDS = 86_400        # 24 hours

_CACHE_FILE = Path(os.getenv("TMPDIR", "/tmp")) / "dcf_gsec_cache.json"

# RBI DBIE API endpoint for 10-year benchmark G-Sec yield
_RBI_DBIE_URL = (
    "https://api.rbi.org.in/api/v1/Gsec"
    "?seriesId=FIMMDA_10YRGSEC"
    "&limit=1"
)


def _load_cache() -> dict | None:
    try:
        if _CACHE_FILE.exists():
            data = json.loads(_CACHE_FILE.read_text())
            age_hours = (time.time() - data.get("timestamp", 0)) / 3600
            if age_hours * 3600 < CACHE_TTL_SECONDS:
                logger.debug(
                    "G-Sec yield cache hit: %.4f%% (age=%.1fh)", data["yield"] * 100, age_hours
                )
                return data
            logger.debug("G-Sec yield cache expired (age=%.1fh)", age_hours)
    except Exception as e:
        logger.warning("Failed to read G-Sec cache from %s: %s", _CACHE_FILE, e)
    return None


def _save_cache(yield_value: float) -> None:
    try:
        _CACHE_FILE.write_text(
            json.dumps({"yield": yield_value, "timestamp": time.time()})
        )
        logger.debug("G-Sec yield cached: %.4f%% → %s", yield_value * 100, _CACHE_FILE)
    except Exception as e:
        logger.warning("Failed to write G-Sec cache to %s: %s", _CACHE_FILE, e)


def fetch_gsec_yield(maturity: str = "10Y", timeout: int = 5) -> float:
    """
    Fetches the current 10-year G-Sec yield (risk-free rate for India).
    Returns a decimal fraction (e.g. 0.0715 = 7.15%).

    Falls back to GSEC_FALLBACK_YIELD (7.0%) if all sources fail.
    Result is cached for 24 hours.
    """
    logger.info("Fetching G-Sec yield (%s)...", maturity)

    cached = _load_cache()
    if cached:
        return cached["yield"]

    # Try yfinance as primary — it has India G-Sec via ^IRX equivalent
    try:
        import yfinance as yf
        gsec = yf.Ticker("IN10Y=RR")
        info = gsec.fast_info
        price = getattr(info, "last_price", None)
        if price and 4.0 < price < 15.0:
            yield_val = round(price / 100, 6)
            logger.info("G-Sec yield from yfinance (IN10Y=RR): %.4f%%", yield_val * 100)
            _save_cache(yield_val)
            return yield_val
        else:
            logger.debug("yfinance IN10Y=RR returned unusable price=%s", price)
    except Exception as e:
        logger.warning("yfinance G-Sec fetch failed: %s", e)

    # Try direct HTTP to RBI DBIE
    try:
        logger.debug("Trying RBI DBIE API: %s", _RBI_DBIE_URL)
        resp = requests.get(_RBI_DBIE_URL, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        records = data.get("data", [])
        if records:
            raw_yield = float(records[0].get("value", 0))
            if 4.0 < raw_yield < 15.0:
                yield_val = round(raw_yield / 100, 6)
                logger.info("G-Sec yield from RBI DBIE: %.4f%%", yield_val * 100)
                _save_cache(yield_val)
                return yield_val
            else:
                logger.warning("RBI DBIE returned out-of-range yield: %s", raw_yield)
        else:
            logger.warning("RBI DBIE returned empty data array")
    except requests.HTTPError as e:
        logger.warning("RBI DBIE HTTP error %s: %s", e.response.status_code, e)
    except requests.RequestException as e:
        logger.warning("RBI DBIE request failed: %s", e)
    except Exception as e:
        logger.warning("RBI DBIE parse error: %s", e)

    logger.warning(
        "All G-Sec sources failed — using fallback yield of %.4f%%", GSEC_FALLBACK_YIELD * 100
    )
    return GSEC_FALLBACK_YIELD


def get_india_market_defaults() -> dict:
    """
    Returns default Indian market parameters for DCF modelling.
    The risk_free_rate is fetched live (with 24h cache); others are constants.
    """
    logger.info("Loading India market defaults...")
    try:
        rfr = fetch_gsec_yield()
        defaults = {
            "risk_free_rate": rfr,
            "erp": INDIA_ERP_DEFAULT,
            "terminal_growth_lo": 0.05,
            "terminal_growth_mid": 0.06,
            "terminal_growth_hi": 0.07,
            "tax_rate_new": 0.2517,
            "tax_rate_old": 0.34944,
            "stable_beta": 1.0,
            "nifty_50_ticker": "^NSEI",
        }
        logger.info(
            "India market defaults: rfr=%.4f%% erp=%.4f%%", rfr * 100, INDIA_ERP_DEFAULT * 100
        )
        return defaults
    except Exception:
        logger.exception("get_india_market_defaults failed — returning hardcoded fallbacks")
        return {
            "risk_free_rate": GSEC_FALLBACK_YIELD,
            "erp": INDIA_ERP_DEFAULT,
            "terminal_growth_lo": 0.05,
            "terminal_growth_mid": 0.06,
            "terminal_growth_hi": 0.07,
            "tax_rate_new": 0.2517,
            "tax_rate_old": 0.34944,
            "stable_beta": 1.0,
            "nifty_50_ticker": "^NSEI",
        }
