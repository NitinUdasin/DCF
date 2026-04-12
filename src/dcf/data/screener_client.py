"""
Screener.in scraper for Indian stock financial data.

Screener.in provides 10-year historical P&L, balance sheet, and cash flow tables.
Primary data source for Indian financials (NSE has no public structured P&L API).

Rate limit: 1 request/second. Session cookie recommended for higher limits.
"""

from __future__ import annotations

import os
import re
import time

import pandas as pd
import requests
from bs4 import BeautifulSoup

from dcf.logger import get_logger

logger = get_logger(__name__)

_BASE_URL = "https://www.screener.in/company"
_REQUEST_DELAY = 1.1   # seconds between requests (polite rate limiting)
_TIMEOUT = 15          # seconds

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}


def _get_session() -> requests.Session:
    """Creates a requests session with optional Screener session cookie."""
    session = requests.Session()
    session.headers.update(_HEADERS)
    session_id = os.getenv("SCREENER_SESSION_ID")
    if session_id:
        session.cookies.set("sessionid", session_id, domain=".screener.in")
        logger.debug("Using SCREENER_SESSION_ID cookie")
    return session


def _parse_number(text: str) -> float:
    """Parses Indian-format numbers like '1,23,456.78' or '12.5%' → float."""
    text = text.strip().replace(",", "").replace("%", "").replace("₹", "")
    try:
        return float(text)
    except ValueError:
        return 0.0


def fetch_screener_data(ticker: str, consolidated: bool = True) -> dict:
    """
    Fetches the Screener.in company page and returns parsed sections.

    Returns dict with keys:
        html: raw HTML string (for downstream parsing)
        soup: BeautifulSoup object
        ticker: str
        consolidated: bool
        error: str | None
    """
    suffix = "consolidated" if consolidated else ""
    url = f"{_BASE_URL}/{ticker.upper()}/{suffix}/"

    logger.info(
        "fetch_screener_data: ticker=%s consolidated=%s url=%s",
        ticker, consolidated, url,
    )
    time.sleep(_REQUEST_DELAY)

    session = _get_session()
    try:
        resp = session.get(url, timeout=_TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        logger.info(
            "Screener fetch OK: %s (%d bytes, status=%d)",
            ticker, len(resp.text), resp.status_code,
        )
        return {
            "html": resp.text, "soup": soup,
            "ticker": ticker, "consolidated": consolidated, "error": None,
        }
    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else "?"
        logger.warning("Screener HTTP %s for %s (consolidated=%s): %s", status, ticker, consolidated, e)
        # Fall back to standalone if consolidated 404s
        if status == 404 and consolidated:
            logger.info("Retrying %s as standalone (consolidated returned 404)", ticker)
            return fetch_screener_data(ticker, consolidated=False)
        return {
            "html": "", "soup": None,
            "ticker": ticker, "consolidated": consolidated, "error": str(e),
        }
    except requests.Timeout:
        logger.error("Screener request timed out after %ds for %s", _TIMEOUT, ticker)
        return {
            "html": "", "soup": None,
            "ticker": ticker, "consolidated": consolidated, "error": f"Timeout after {_TIMEOUT}s",
        }
    except Exception as e:
        logger.exception("fetch_screener_data unexpected error for %s", ticker)
        return {
            "html": "", "soup": None,
            "ticker": ticker, "consolidated": consolidated, "error": str(e),
        }


def _parse_financial_table(soup: BeautifulSoup, section_id: str) -> pd.DataFrame:
    """
    Parses a specific financial table from the Screener page.
    section_id: "profit-loss" | "balance-sheet" | "cash-flow"

    Returns a DataFrame with FY year strings as columns and metric names as index.
    Values in ₹ Crores.
    """
    logger.debug("_parse_financial_table: section=%s", section_id)
    try:
        section = soup.find("section", {"id": section_id})
        if not section:
            logger.warning("Section '%s' not found in Screener HTML", section_id)
            return pd.DataFrame()

        table = section.find("table")
        if not table:
            logger.warning("No table found inside section '%s'", section_id)
            return pd.DataFrame()

        # Extract column headers (years)
        header_row = table.find("thead")
        headers: list[str] = []
        if header_row:
            headers = [th.get_text(strip=True) for th in header_row.find_all("th")]
            headers = [h for h in headers if h]

        rows_data: dict[str, list] = {}
        tbody = table.find("tbody")
        if tbody:
            for tr in tbody.find_all("tr"):
                cells = tr.find_all("td")
                if not cells:
                    continue
                row_name = cells[0].get_text(strip=True)
                if not row_name:
                    continue
                values = [_parse_number(td.get_text(strip=True)) for td in cells[1:]]
                rows_data[row_name] = values

        if not rows_data or len(headers) < 2:
            logger.warning(
                "Section '%s': empty rows (%d) or not enough headers (%d)",
                section_id, len(rows_data), len(headers),
            )
            return pd.DataFrame()

        year_cols = headers[1:]
        df = pd.DataFrame(rows_data, index=year_cols).T
        logger.debug(
            "Parsed section '%s': %d metrics × %d years",
            section_id, df.shape[0], df.shape[1],
        )
        return df
    except Exception as e:
        logger.exception("_parse_financial_table failed for section '%s': %s", section_id, e)
        return pd.DataFrame()


def parse_income_statement(screener_data: dict) -> pd.DataFrame:
    """
    Returns P&L DataFrame.
    Index: metric names. Columns: FY year strings (e.g. "Mar 2025").
    Values in ₹ Crores.
    """
    soup = screener_data.get("soup")
    if not soup:
        logger.warning("parse_income_statement: no soup available (ticker=%s)", screener_data.get("ticker"))
        return pd.DataFrame()
    return _parse_financial_table(soup, "profit-loss")


def parse_balance_sheet(screener_data: dict) -> pd.DataFrame:
    """Returns Balance Sheet DataFrame. Values in ₹ Crores."""
    soup = screener_data.get("soup")
    if not soup:
        logger.warning("parse_balance_sheet: no soup available")
        return pd.DataFrame()
    return _parse_financial_table(soup, "balance-sheet")


def parse_cash_flow_statement(screener_data: dict) -> pd.DataFrame:
    """Returns Cash Flow DataFrame. Values in ₹ Crores."""
    soup = screener_data.get("soup")
    if not soup:
        logger.warning("parse_cash_flow_statement: no soup available")
        return pd.DataFrame()
    return _parse_financial_table(soup, "cash-flow")


def extract_key_ratios(screener_data: dict) -> dict:
    """
    Extracts key company ratios from the Screener page top section.

    Returns dict with:
        current_revenue, avg_operating_margin_5y, revenue_cagr_5y,
        debt_to_equity, promoter_holding, promoter_pledge_pct,
        roe, roce, market_cap, current_price, book_value
    """
    logger.debug("extract_key_ratios for ticker=%s", screener_data.get("ticker"))
    result = {
        "current_revenue": 0.0,
        "avg_operating_margin_5y": 0.0,
        "revenue_cagr_5y": 0.0,
        "debt_to_equity": 0.0,
        "promoter_holding": 0.0,
        "promoter_pledge_pct": 0.0,
        "roe": 0.0,
        "roce": 0.0,
        "market_cap": 0.0,
        "current_price": 0.0,
        "book_value": 0.0,
    }

    soup = screener_data.get("soup")
    if not soup:
        return result

    try:
        ratios_ul = soup.find("ul", {"id": "top-ratios"})
        if not ratios_ul:
            ratios_ul = soup.find("ul", class_=re.compile("company-ratios|top-ratios"))

        if ratios_ul:
            for li in ratios_ul.find_all("li"):
                name_el = li.find("span", class_="name")
                value_el = li.find("span", class_="value") or li.find("span", class_="number")
                if not name_el or not value_el:
                    continue
                name = name_el.get_text(strip=True).lower()
                value_text = value_el.get_text(strip=True)
                value = _parse_number(value_text)

                if "market cap" in name:
                    result["market_cap"] = value
                elif "current price" in name or "price" in name:
                    result["current_price"] = value
                elif "book value" in name:
                    result["book_value"] = value
                elif "debt / equity" in name or "debt/equity" in name:
                    result["debt_to_equity"] = value
                elif "roe" in name or "return on equity" in name:
                    result["roe"] = value / 100 if value > 1 else value
                elif "roce" in name or "return on capital" in name:
                    result["roce"] = value / 100 if value > 1 else value
        else:
            logger.warning(
                "extract_key_ratios: top-ratios section not found for %s",
                screener_data.get("ticker"),
            )
    except Exception as e:
        logger.exception("extract_key_ratios: error parsing ratios for %s: %s",
                         screener_data.get("ticker"), e)

    try:
        shareholding_section = soup.find("section", {"id": "shareholding"})
        if shareholding_section:
            text = shareholding_section.get_text()
            match = re.search(r"Promoters?\s*[:\s]+(\d+\.?\d*)\s*%?", text, re.IGNORECASE)
            if match:
                result["promoter_holding"] = float(match.group(1)) / 100
                logger.debug("Promoter holding: %.2f%%", result["promoter_holding"] * 100)

            pledge_match = re.search(r"Pledged\s*[:\s]+(\d+\.?\d*)\s*%?", text, re.IGNORECASE)
            if pledge_match:
                result["promoter_pledge_pct"] = float(pledge_match.group(1)) / 100
                logger.debug("Promoter pledge: %.2f%%", result["promoter_pledge_pct"] * 100)
        else:
            logger.debug("Shareholding section not found — pledge/promoter data unavailable")
    except Exception as e:
        logger.warning("extract_key_ratios: shareholding parse failed: %s", e)

    logger.debug(
        "Key ratios extracted: mc=₹%.0f Cr price=₹%.2f roe=%.2f%% roce=%.2f%%",
        result["market_cap"], result["current_price"],
        result["roe"] * 100, result["roce"] * 100,
    )
    return result


def compute_revenue_metrics(income_df: pd.DataFrame) -> dict:
    """
    Computes revenue CAGR and operating margin metrics from P&L DataFrame.

    Returns dict: current_revenue, revenue_cagr_3y, revenue_cagr_5y,
                  avg_operating_margin_5y, last_operating_margin
    """
    logger.debug("compute_revenue_metrics: income_df shape=%s", income_df.shape)
    result = {
        "current_revenue": 0.0,
        "revenue_cagr_3y": 0.0,
        "revenue_cagr_5y": 0.0,
        "avg_operating_margin_5y": 0.0,
        "last_operating_margin": 0.0,
    }

    if income_df.empty:
        logger.warning("compute_revenue_metrics: income_df is empty")
        return result

    try:
        revenue_row = None
        for label in ["Sales", "Revenue from Operations", "Net Sales", "Revenue"]:
            if label in income_df.index:
                revenue_row = income_df.loc[label]
                logger.debug("Revenue row found under label '%s'", label)
                break

        if revenue_row is not None and len(revenue_row) >= 2:
            revenue_vals = revenue_row.dropna().astype(float).tolist()
            if revenue_vals:
                result["current_revenue"] = revenue_vals[-1]
                logger.debug("Current revenue: ₹%.2f Cr (%d years of data)", revenue_vals[-1], len(revenue_vals))
                if len(revenue_vals) >= 4:
                    n3 = len(revenue_vals) - 4
                    result["revenue_cagr_3y"] = round(
                        (revenue_vals[-1] / revenue_vals[n3]) ** (1 / 3) - 1, 4
                    ) if revenue_vals[n3] > 0 else 0.0
                if len(revenue_vals) >= 6:
                    n5 = len(revenue_vals) - 6
                    result["revenue_cagr_5y"] = round(
                        (revenue_vals[-1] / revenue_vals[n5]) ** (1 / 5) - 1, 4
                    ) if revenue_vals[n5] > 0 else 0.0
        else:
            logger.warning("compute_revenue_metrics: revenue row not found in P&L")
    except Exception as e:
        logger.exception("compute_revenue_metrics: error computing revenue CAGR: %s", e)

    try:
        margin_row = None
        for label in ["OPM %", "Operating Profit Margin %", "EBIT Margin", "Operating Margin"]:
            if label in income_df.index:
                margin_row = income_df.loc[label]
                logger.debug("Margin row found under label '%s'", label)
                break

        if margin_row is not None:
            margin_vals = margin_row.dropna().astype(float).tolist()
            if margin_vals:
                last_5 = margin_vals[-5:] if len(margin_vals) >= 5 else margin_vals
                result["avg_operating_margin_5y"] = round(sum(last_5) / len(last_5) / 100, 4)
                result["last_operating_margin"] = round(margin_vals[-1] / 100, 4)
                logger.debug(
                    "Operating margin: last=%.2f%% avg5y=%.2f%%",
                    result["last_operating_margin"] * 100,
                    result["avg_operating_margin_5y"] * 100,
                )
        else:
            logger.warning("compute_revenue_metrics: operating margin row not found")
    except Exception as e:
        logger.exception("compute_revenue_metrics: error computing margins: %s", e)

    return result


def infer_sector(screener_data: dict) -> str:
    """Extracts sector/industry label from Screener page header."""
    soup = screener_data.get("soup")
    if not soup:
        return ""
    try:
        for tag in soup.find_all(["p", "span", "a"], class_=re.compile("sector|industry")):
            text = tag.get_text(strip=True)
            if text:
                logger.debug("Sector from tag class: %r", text)
                return text

        company_info = soup.find("div", class_=re.compile("company-info|about"))
        if company_info:
            text = company_info.get_text()
            match = re.search(r"Sector\s*[:\s]+([^\n•|]+)", text)
            if match:
                sector = match.group(1).strip()
                logger.debug("Sector from company-info div: %r", sector)
                return sector

        logger.debug("infer_sector: sector not found for %s", screener_data.get("ticker"))
        return ""
    except Exception as e:
        logger.warning("infer_sector failed for %s: %s", screener_data.get("ticker"), e)
        return ""


def get_company_name(screener_data: dict) -> str:
    """Extracts company name from Screener page title."""
    soup = screener_data.get("soup")
    if not soup:
        return ""
    try:
        h1 = soup.find("h1")
        name = h1.get_text(strip=True) if h1 else ""
        logger.debug("Company name: %r", name)
        return name
    except Exception as e:
        logger.warning("get_company_name failed: %s", e)
        return ""
