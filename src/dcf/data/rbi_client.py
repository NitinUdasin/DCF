"""
Indian risk-free rate: the 10-year G-Sec yield published on the RBI home page.

RBI has no public API for it, so the "Government Securities Market" box is parsed. A fetched
yield is reused for 24 hours. If RBI can't be reached, the last fetched yield is used, and a fixed
7% only if that is missing or old. The source and date always go with the number.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from dcf.data.json_file import write_json_atomic
from dcf.logger import get_logger

logger = get_logger(__name__)

# ── Constants ────────────────────────────────────────────────────────────────

INDIA_ERP_DEFAULT = 0.08          # India Equity Risk Premium (Damodaran Jan 2025)
GSEC_FALLBACK_YIELD = 0.07        # Fallback if live fetch fails
_CACHE_TTL = timedelta(hours=24)
_MAX_AGE = timedelta(days=30)     # An older yield says little about today's

_CACHE_FILE = Path(__file__).resolve().parents[3] / "data" / "gsec_yield.json"
_RBI_URL = "https://www.rbi.org.in/"
_TIMEOUT = 10                     # seconds


@dataclass(frozen=True)
class GsecYield:
    value: float        # decimal fraction, e.g. 0.0728
    source: str         # shown to the user
    as_of: str = ""     # ISO date of the market yield; empty for the fixed fallback
    fetched_at: str = ""


def _load_cache() -> GsecYield | None:
    try:
        cached = GsecYield(**json.loads(_CACHE_FILE.read_text(encoding="utf-8")))
        date.fromisoformat(cached.as_of)
        datetime.fromisoformat(cached.fetched_at)
        return cached
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError) as e:
        logger.warning("Ignoring unreadable G-Sec cache %s: %s", _CACHE_FILE, e)
        return None


def _parse_rbi_page(html: str, today: date) -> tuple[float, date]:
    """
    Finds e.g. "6.94% GS 2036 : 7.2825% #" for the bond maturing about 10 years from now, and the
    date below the box. Raises ValueError if the page doesn't hold a plausible, recent yield.
    """
    text = re.sub(r"\s+", " ", BeautifulSoup(html, "lxml").get_text(" "))
    start = text.find("Government Securities Market")
    box = text[start:start + 800] if start >= 0 else ""
    bonds = [
        (abs(int(year) - today.year - 10), float(value))
        for year, value in re.findall(r"% GS (20\d\d) ?: ?(\d+\.\d+) ?%", box)
    ]
    as_on = re.search(r"# as on ([A-Z][a-z]+ \d{1,2}, \d{4})", box)
    if not bonds or not as_on:
        raise ValueError("the G-Sec yields were not found on the page")

    years_off, value = min(bonds)
    if years_off > 1:
        raise ValueError("no bond with about 10 years to maturity is listed")
    if not 4.0 < value < 15.0:
        raise ValueError(f"implausible yield {value}%")
    as_of = datetime.strptime(as_on.group(1), "%B %d, %Y").date()
    if today - as_of > _MAX_AGE:
        raise ValueError(f"the page is out of date ({as_of})")
    return round(value / 100, 6), as_of


def fetch_gsec() -> GsecYield:
    """Current 10-year G-Sec yield with its source. Never raises."""
    now = datetime.now(UTC)
    cached = _load_cache()
    if cached and now - datetime.fromisoformat(cached.fetched_at) < _CACHE_TTL:
        logger.debug("G-Sec yield cache hit: %s", cached)
        return cached

    try:
        resp = requests.get(_RBI_URL, timeout=_TIMEOUT)
        resp.raise_for_status()
        value, as_of = _parse_rbi_page(resp.text, date.today())
        result = GsecYield(value, "RBI", as_of.isoformat(), now.isoformat(timespec="seconds"))
        logger.info("G-Sec yield from RBI: %.4f%% (as of %s)", value * 100, as_of)
    except (requests.RequestException, ValueError) as e:
        logger.warning("RBI G-Sec yield not available: %s", e)
        if cached and date.today() - date.fromisoformat(cached.as_of) <= _MAX_AGE:
            return GsecYield(
                cached.value, "RBI, last saved value", cached.as_of, cached.fetched_at
            )
        logger.warning("Using the fixed G-Sec yield of %.2f%%", GSEC_FALLBACK_YIELD * 100)
        return GsecYield(GSEC_FALLBACK_YIELD, "fixed default, not a market rate")

    try:
        write_json_atomic(_CACHE_FILE, asdict(result))
    except OSError as e:
        logger.warning("Failed to write G-Sec cache to %s: %s", _CACHE_FILE, e)
    return result


def fetch_gsec_yield() -> float:
    """Current 10-year G-Sec yield as a decimal fraction (e.g. 0.0728 = 7.28%)."""
    return fetch_gsec().value


def get_india_market_defaults() -> dict:
    """
    Returns default Indian market parameters for DCF modelling.
    The risk_free_rate is fetched from RBI (with 24h cache); others are constants.
    """
    logger.info("Loading India market defaults...")
    try:
        gsec = fetch_gsec()
        rfr = gsec.value
        defaults = {
            "risk_free_rate": rfr,
            "risk_free_source": gsec.source,
            "risk_free_as_of": gsec.as_of,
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
            "risk_free_source": "fixed default, not a market rate",
            "risk_free_as_of": "",
            "erp": INDIA_ERP_DEFAULT,
            "terminal_growth_lo": 0.05,
            "terminal_growth_mid": 0.06,
            "terminal_growth_hi": 0.07,
            "tax_rate_new": 0.2517,
            "tax_rate_old": 0.34944,
            "stable_beta": 1.0,
            "nifty_50_ticker": "^NSEI",
        }
