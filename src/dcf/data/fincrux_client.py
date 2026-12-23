"""
Fincrux API client with a file cache — primary source for Indian financial statements.

Cache-first: DATA_FOLDER_PATH/{SYMBOL}.json is used when it exists; only a missing (or
force-refreshed) company is downloaded, then saved there for next time.

The cache folder may be shared with the InvestmentTopDown apps, so entries keep their format:
    {symbol, basis, fetched_at, notes, raw: <API response>}
Statements requested explicitly as standalone go to a "standalone" sub-folder, so they never
replace the consolidated file those apps read.

The API key travels in the query string, so request URLs and `requests` exception texts must
never be logged or shown.

Docs: https://fincrux.org/docs/company-financials
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

import requests

from dcf.data.json_file import write_json_atomic
from dcf.logger import get_logger

logger = get_logger(__name__)

_DEFAULT_BASE_URL = "https://api.fincrux.org"
_DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "fincrux"
_TIMEOUT = 30            # seconds
_OLD_CACHE_DAYS = 100    # a new quarter has been reported by then
_OLD_RESULTS_MONTHS = 19  # latest year-end this old: company stopped reporting on this basis

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1
)}


class FincruxError(Exception):
    """Fincrux data could not be obtained. The message is safe to log and show."""


class FincruxNotFoundError(FincruxError):
    """HTTP 404: unknown symbol, or no statements of the requested type."""


# ── Cache ─────────────────────────────────────────────────────────────────────

def _cache_dir() -> Path:
    configured = (os.getenv("DATA_FOLDER_PATH") or "").strip()
    return Path(configured) if configured else _DEFAULT_CACHE_DIR


def _normalise_symbol(ticker: str) -> str:
    return re.sub(r"\.(NS|BO)$", "", ticker.strip().upper())


def _cache_file(symbol: str, consolidated: bool) -> Path:
    name = re.sub(r"[^A-Z0-9&_-]", "_", symbol) + ".json"
    return _cache_dir() / name if consolidated else _cache_dir() / "standalone" / name


def _has_statements(raw: object) -> bool:
    data = raw.get("data") if isinstance(raw, dict) else None
    return isinstance(data, dict) and bool(data.get("profit_and_loss"))


def _read_cache(file: Path) -> dict | None:
    """Returns the cached entry, or None when it is missing or unusable."""
    try:
        entry = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        logger.warning("Fincrux cache file %s is unreadable (%s) — ignoring it", file, e)
        return None
    if not isinstance(entry, dict) or not _has_statements(entry.get("raw")):
        logger.warning("Fincrux cache file %s holds no statements — ignoring it", file)
        return None
    return entry


def _write_cache(file: Path, entry: dict) -> None:
    try:
        write_json_atomic(file, entry)
        logger.info("Fincrux cache saved: %s", file)
    except OSError as e:
        # The data itself is fine; only the next request loses the benefit
        logger.error("Could not save Fincrux cache file %s: %s", file, e)


# ── API ───────────────────────────────────────────────────────────────────────

def _download(symbol: str, statement_type: str) -> dict:
    api_key = (os.getenv("FINCRUX_API_KEY") or "").strip()
    if not api_key:
        raise FincruxError(f"{symbol} is not in the data folder and FINCRUX_API_KEY is not set.")
    base_url = (os.getenv("FINCRUX_BASE_URL") or "").strip().rstrip("/") or _DEFAULT_BASE_URL

    logger.info("Fincrux API call: financials/%s (%s)", symbol, statement_type)
    try:
        resp = requests.get(
            f"{base_url}/api/financials/{quote(symbol, safe='')}",
            params={"statement_type": statement_type, "api_key": api_key},
            timeout=_TIMEOUT,
        )
    except requests.Timeout:
        raise FincruxError(f"Fincrux did not answer within {_TIMEOUT}s.") from None
    except requests.RequestException as e:
        # str(e) contains the URL and therefore the key
        raise FincruxError(f"Could not reach Fincrux ({type(e).__name__}).") from None

    try:
        body = resp.json()
    except ValueError:
        body = None

    # The throttled response format is undocumented: accept HTTP 429 or a retry field
    retry = resp.headers.get("Retry-After")
    if isinstance(body, dict):
        retry = retry or body.get("retry_after") or body.get("retry_after_seconds")
    if resp.status_code == 429 or (retry and not _has_statements(body)):
        when = f" Retry after: {retry}." if retry else ""
        raise FincruxError(f"Fincrux request limit reached.{when}")
    if resp.status_code == 404:
        raise FincruxNotFoundError(f"Fincrux has no {statement_type} statements for {symbol}.")
    if resp.status_code in (401, 403):
        raise FincruxError("Fincrux refused the API key — check FINCRUX_API_KEY.")
    if not resp.ok:
        raise FincruxError(f"Fincrux returned HTTP {resp.status_code}.")
    if not _has_statements(body):
        # Never cache an error body that was sent with HTTP 200
        raise FincruxError(f"Fincrux returned no financial statements for {symbol}.")
    return body


def fetch_company(ticker: str, consolidated: bool = True, force_refresh: bool = False) -> dict:
    """
    Returns the entry {symbol, basis, fetched_at, notes, raw, from_cache} for a company:
    from the cache folder if present, else from the API (and then cached).

    Consolidated requests fall back to standalone statements when no consolidated ones exist.
    Raises FincruxError when the data can't be obtained.
    """
    symbol = _normalise_symbol(ticker)
    file = _cache_file(symbol, consolidated)

    if not force_refresh:
        entry = _read_cache(file)
        if entry is None and not consolidated:
            # The main file already holds standalone statements if there are no consolidated ones
            main = _read_cache(_cache_file(symbol, True))
            entry = main if main and main.get("basis") == "standalone" else None
        if entry is not None:
            logger.info("Fincrux cache hit: %s (fetched %s)", symbol, entry.get("fetched_at"))
            return {**entry, "from_cache": True}

    basis = "consolidated" if consolidated else "standalone"
    notes: list[str] = []
    try:
        raw = _download(symbol, basis)
    except FincruxNotFoundError:
        if not consolidated:
            raise
        notes.append("No consolidated statements on Fincrux; standalone used.")
        basis = "standalone"
        raw = _download(symbol, basis)

    entry = {
        "symbol": symbol,
        "basis": basis,
        "fetched_at": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "notes": notes,
        "raw": raw,
    }
    _write_cache(file, entry)
    return {**entry, "from_cache": False}


# ── Parsing ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Period:
    """One statement column, e.g. "Mar 2023\\n (S)\\n 15m"."""
    year: int
    month: int
    standalone: bool = False   # standalone figures inside a consolidated table
    months: int = 12           # length of the reporting period


def _parse_number(value: object) -> float | None:
    """'₹9,45,949Cr.' → 945949.0, '+8%' → 8.0; None when there is no number."""
    text = re.sub(r"[₹,%\s]|Cr\.?", "", str(value if value is not None else ""))
    try:
        return float(text)
    except ValueError:
        return None


def _parse_period(header: object) -> Period | None:
    """Returns None for 'TTM' and anything else that isn't a dated column."""
    parts = str(header).split()
    if len(parts) < 2 or parts[0].lower() not in _MONTHS or not re.fullmatch(r"\d{4}", parts[1]):
        return None
    months = next((int(p[:-1]) for p in parts[2:] if re.fullmatch(r"\d+m", p)), 12)
    return Period(int(parts[1]), _MONTHS[parts[0].lower()], "(S)" in parts[2:], months)


def _row(table: object, *labels: str) -> list[tuple[Period, float]]:
    """Dated, non-blank values of the first row matching one of the labels, oldest first."""
    if not isinstance(table, list) or len(table) < 2:
        return []
    periods = [_parse_period(h) for h in table[0][1:]]
    wanted = {label.lower() for label in labels}
    for row in table[1:]:
        # Labels can carry help text after a line break
        if row and str(row[0]).split("\n")[0].strip().lower() in wanted:
            pairs = zip(periods, map(_parse_number, row[1:]), strict=False)
            found = [(p, v) for p, v in pairs if p is not None and v is not None]
            return sorted(found, key=lambda pv: (pv[0].year, pv[0].month))
    return []


def _latest(series: list[tuple[Period, float]]) -> float:
    return series[-1][1] if series else 0.0


def _cagr(series: list[tuple[Period, float]], years: int) -> float | None:
    """CAGR to the latest year; None unless both ends are comparable 12-month years."""
    if not series:
        return None
    end, end_value = series[-1]
    for start, start_value in series:
        if (start.year, start.month) == (end.year - years, end.month):
            comparable = (
                start.standalone == end.standalone and start.months == end.months == 12
            )
            if comparable and start_value > 0 and end_value > 0:
                return round((end_value / start_value) ** (1 / years) - 1, 4)
    return None


def _sales_to_capital(
    revenue: list[tuple[Period, float]], sheet: object
) -> tuple[float | None, float | None]:
    """
    (5-year ratio on new capital, overall ratio); None where it can't be calculated.

    New capital: change in revenue ÷ change in capital over 5 years. This is what the projection
    needs, as it divides *added* revenue by the ratio.
    Overall: latest revenue ÷ all capital. Capital = equity + borrowings (Fincrux has no cash line).
    """
    equity = dict(_row(sheet, "Equity Capital"))
    reserves = dict(_row(sheet, "Reserves"))
    borrowings = dict(_row(sheet, "Borrowings"))
    capital = {
        p: equity[p] + reserves[p] + borrowings[p]
        for p in equity if p in reserves and p in borrowings
    }
    if not revenue or revenue[-1][0] not in capital:
        return None, None
    end, end_revenue = revenue[-1]
    end_capital = capital[end]
    overall = None
    if end_capital > 0 and end_revenue > 0:
        overall = round(end_revenue * 12 / end.months / end_capital, 2)

    start = Period(end.year - 5, end.month, end.standalone)
    start_revenue = dict(revenue).get(start)
    start_capital = capital.get(start)
    if end.months != 12 or start_revenue is None or not start_capital or start_capital < 0:
        return None, overall
    added_revenue, added_capital = end_revenue - start_revenue, end_capital - start_capital
    # With little new capital the ratio is mostly noise
    if added_revenue <= 0 or added_capital < 0.10 * start_capital:
        return None, overall
    return round(added_revenue / added_capital, 2), overall


def extract_financials(entry: dict) -> dict:
    """
    Maps a Fincrux entry to the app's raw-data fields.
    Monetary values in ₹ Crores, rates as decimal fractions. `data_notes` lists what the user
    should know about the figures, `data_warnings` what makes them outdated.
    """
    data = entry["raw"]["data"]
    pnl, sheet = data.get("profit_and_loss"), data.get("balance_sheet")
    top = data.get("top_ratios") or {}
    notes = list(entry.get("notes") or [])
    warnings: list[str] = []

    # ── Revenue: last full financial year, as the Assumptions page states (not TTM) ──
    revenue = _row(pnl, "Sales", "Revenue")
    latest = revenue[-1][0] if revenue else None
    current_revenue = _latest(revenue)
    if latest and latest.months != 12:
        current_revenue = round(current_revenue * 12 / latest.months, 2)
        notes.append(f"Latest financial year has {latest.months} months; revenue is annualised.")
    cagr_3y, cagr_5y = _cagr(revenue, 3), _cagr(revenue, 5)
    missing = [f"{n}Y" for n, value in ((3, cagr_3y), (5, cagr_5y)) if value is None]
    if missing:
        notes.append(
            f"{' and '.join(missing)} revenue CAGR unavailable (too little comparable history); "
            "shown as 0%."
        )

    # ── EBIT margin: Fincrux's OPM % is before depreciation, so it would overstate EBIT ──
    operating_profit = dict(_row(pnl, "Operating Profit"))
    depreciation = dict(_row(pnl, "Depreciation"))
    margins = [
        (operating_profit[p] - depreciation[p]) / sales
        for p, sales in revenue
        if sales > 0 and p in operating_profit and p in depreciation
    ][-5:]

    # ── Balance sheet: latest column, which may be a half-year ──
    borrowings = _latest(_row(sheet, "Borrowings", "Borrowing"))
    equity = _latest(_row(sheet, "Equity Capital")) + _latest(_row(sheet, "Reserves"))

    market_cap = _parse_number(top.get("Market Cap")) or 0.0
    price = _parse_number(top.get("Current Price")) or 0.0
    is_lender = bool(_row(pnl, "Financing Profit"))

    # Lenders' borrowings fund loans, not operations, so the ratio means nothing for them
    s2c_5y, s2c_overall = (None, None) if is_lender else _sales_to_capital(revenue, sheet)

    # ── Age of the figures ──
    now = datetime.now(UTC)
    fetched_at = entry.get("fetched_at") or ""
    try:
        age_days = (now - datetime.fromisoformat(fetched_at)).days
    except (TypeError, ValueError):
        age_days = None
    if age_days is not None and age_days > _OLD_CACHE_DAYS:
        warnings.append(
            f"Saved Fincrux data is {age_days} days old; tick 'Download latest data' to update it."
        )
    if latest:
        months_old = (now.year - latest.year) * 12 + now.month - latest.month
        if months_old > _OLD_RESULTS_MONTHS:
            warnings.append(
                f"The latest {entry['basis']} results are for the year ended "
                f"{latest.month:02d}/{latest.year}. Try the other Financials option."
            )
    notes.append("Promoter pledge isn't provided by Fincrux — check it on NSE/BSE.")

    return {
        "company_name": entry["raw"].get("company") or entry["symbol"],
        # Fincrux sends no sector, but lenders have their own statement layout
        "sector": "Financial Services" if is_lender else "",
        "financial_year": f"FY{latest.year % 100:02d}" if latest else "",
        "is_consolidated": entry["basis"] == "consolidated"
        and not (latest and latest.standalone),
        "current_revenue": current_revenue,
        "revenue_cagr_3y": cagr_3y or 0.0,
        "revenue_cagr_5y": cagr_5y or 0.0,
        "last_operating_margin": round(margins[-1], 4) if margins else 0.0,
        "avg_operating_margin_5y": round(sum(margins) / len(margins), 4) if margins else 0.0,
        "sales_to_capital_5y": s2c_5y or 0.0,
        "sales_to_capital_overall": s2c_overall or 0.0,
        "total_debt": borrowings,
        "debt_to_equity": round(borrowings / equity, 4) if equity > 0 else 0.0,
        "book_value": _parse_number(top.get("Book Value")) or 0.0,
        "roe": round((_parse_number(top.get("ROE")) or 0.0) / 100, 4),
        "roce": round((_parse_number(top.get("ROCE")) or 0.0) / 100, 4),
        "promoter_holding": round(
            _latest(_row(data.get("shareholding_quarterly"), "Promoters")) / 100, 4
        ),
        "promoter_pledge_pct": None,   # unknown, which is not the same as 0%
        "market_cap": market_cap,
        "current_price": price,
        "shares_outstanding": round(market_cap / price, 4) if price > 0 else 0.0,
        "statements_fetched_at": fetched_at,
        "statements_from_cache": bool(entry.get("from_cache")),
        "data_notes": notes,
        "data_warnings": warnings,
    }


def fetch_financials(
    ticker: str, consolidated: bool = True, force_refresh: bool = False
) -> dict:
    """Cache-first fetch plus parsing. Raises FincruxError when no data can be obtained."""
    return extract_financials(fetch_company(ticker, consolidated, force_refresh))
