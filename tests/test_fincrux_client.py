"""Tests for dcf.data.fincrux_client. HTTP mocked with `responses`; cache in tmp_path."""

import copy
import json
import logging

import pytest
import requests
import responses

from dcf.agent.nodes import node_fetch_data
from dcf.data import fincrux_client as fc

_URL = "https://fincrux.test/api/financials/TCS"
_KEY = "secret-key-123"
_YEARS = ["Mar 2021", "Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]

_RAW = {
    "success": "true",
    "company": "TATA CONSULTANCY SERV LT",
    "trading_symbol": "TCS",
    "data": {
        "statement_type": "consolidated",
        "top_ratios": {
            "ROE": "51.8%", "ROCE": "63.0%", "Book Value": "₹329",
            "Market Cap": "₹9,45,949Cr.", "Current Price": "₹2,614",
        },
        "profit_and_loss": [
            ["Category", *_YEARS, "TTM"],
            ["Sales", "1,000", "1,100", "1,210", "1,331", "1,464.1", "1,610.51", "1,700"],
            ["Operating Profit", "300", "330", "363", "399.3", "439.23", "483.153", "500"],
            ["OPM %", "30%", "30%", "30%", "30%", "30%", "30%", "29%"],
            ["Depreciation", "100", "110", "121", "133.1", "146.41", "161.051", "170"],
        ],
        "balance_sheet": [
            ["Category", "Mar 2026", "Sep 2026"],
            ["Equity Capital", "362", "400"],
            ["Reserves", "106,878", "99,600"],
            ["Borrowings", "11,283", "20,000"],
        ],
        "shareholding_quarterly": [["Category", "Sep 2026"], ["Promoters", "71.77%"]],
    },
}


def _entry(raw=None, **overrides):
    return {
        "symbol": "TCS", "basis": "consolidated", "fetched_at": "2026-12-22T15:55:22.545Z",
        "notes": [], "raw": raw or copy.deepcopy(_RAW), **overrides,
    }


@pytest.fixture(autouse=True)
def cache_dir(tmp_path, monkeypatch):
    folder = tmp_path / "cache"
    monkeypatch.setenv("DATA_FOLDER_PATH", str(folder))
    monkeypatch.setenv("FINCRUX_API_KEY", _KEY)
    monkeypatch.setenv("FINCRUX_BASE_URL", "https://fincrux.test/")
    return folder


def _save(folder, entry, name="TCS.json"):
    file = folder / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(entry), encoding="utf-8")
    return file


class TestCache:
    @responses.activate
    def test_cached_company_makes_no_api_call(self, cache_dir):
        _save(cache_dir, _entry())
        assert fc.fetch_company("tcs.ns")["from_cache"] is True
        assert len(responses.calls) == 0

    @responses.activate
    def test_missing_company_is_downloaded_once_and_saved(self, cache_dir):
        responses.get(_URL, json=_RAW)
        assert fc.fetch_company("TCS")["from_cache"] is False
        assert fc.fetch_company("TCS")["from_cache"] is True
        assert len(responses.calls) == 1
        assert responses.calls[0].request.params == {
            "statement_type": "consolidated", "api_key": _KEY,
        }
        saved = json.loads((cache_dir / "TCS.json").read_text(encoding="utf-8"))
        assert set(saved) == {"symbol", "basis", "fetched_at", "notes", "raw"}
        assert saved["fetched_at"].endswith("Z")
        assert [f.name for f in cache_dir.iterdir()] == ["TCS.json"]

    @responses.activate
    def test_force_refresh_downloads_again(self, cache_dir):
        _save(cache_dir, _entry())
        responses.get(_URL, json=_RAW)
        assert fc.fetch_company("TCS", force_refresh=True)["from_cache"] is False

    @responses.activate
    def test_failed_refresh_keeps_the_old_file(self, cache_dir):
        file = _save(cache_dir, _entry())
        before = file.read_bytes()
        responses.get(_URL, json={"success": "false"})
        with pytest.raises(fc.FincruxError):
            fc.fetch_company("TCS", force_refresh=True)
        assert file.read_bytes() == before

    @responses.activate
    def test_corrupt_file_is_downloaded_again(self, cache_dir):
        _save(cache_dir, _entry()).write_text("{broken", encoding="utf-8")
        responses.get(_URL, json=_RAW)
        assert fc.fetch_company("TCS")["from_cache"] is False

    @responses.activate
    def test_standalone_does_not_touch_the_consolidated_file(self, cache_dir):
        file = _save(cache_dir, _entry())
        before = file.read_bytes()
        responses.get(_URL, json=_RAW)
        assert fc.fetch_company("TCS", consolidated=False)["basis"] == "standalone"
        assert file.read_bytes() == before
        assert (cache_dir / "standalone" / "TCS.json").exists()

    @responses.activate
    def test_falls_back_to_standalone_on_404(self, cache_dir):
        responses.get(_URL, status=404, json={})
        responses.get(_URL, json=_RAW)
        entry = fc.fetch_company("TCS")
        assert entry["basis"] == "standalone"
        assert entry["notes"]
        # and a later standalone request reuses that file
        assert fc.fetch_company("TCS", consolidated=False)["from_cache"] is True

    def test_symbol_cannot_escape_the_folder(self, cache_dir):
        assert fc._cache_file("../../X", True).parent == cache_dir
        assert fc._cache_file("M&M", True).name == "M&M.json"


class TestErrors:
    @pytest.mark.parametrize("reply, message", [
        ({"status": 401, "json": {}}, "API key"),
        ({"status": 404, "json": {}}, "no standalone statements"),
        ({"status": 429, "json": {}, "headers": {"Retry-After": "42"}}, "42"),
        ({"status": 200, "json": {"retry_after": 30}}, "limit"),
        ({"status": 500, "body": "oops"}, "500"),
        ({"status": 200, "json": {"success": "false"}}, "no financial statements"),
        ({"body": requests.ConnectionError(f"{_URL}?api_key={_KEY}")}, "Could not reach"),
        ({"body": requests.Timeout(f"{_URL}?api_key={_KEY}")}, "did not answer"),
    ])
    @responses.activate
    def test_clear_message_without_key_and_nothing_cached(self, cache_dir, caplog, reply, message):
        responses.get(_URL, **reply)
        with caplog.at_level(logging.DEBUG), pytest.raises(fc.FincruxError, match=message) as err:
            fc.fetch_company("TCS")
        assert _KEY not in str(err.value) + caplog.text
        assert not cache_dir.exists()

    @responses.activate
    def test_missing_key(self, monkeypatch):
        monkeypatch.delenv("FINCRUX_API_KEY")
        with pytest.raises(fc.FincruxError, match="FINCRUX_API_KEY is not set"):
            fc.fetch_company("TCS")


class TestExtract:
    def test_figures(self):
        out = fc.extract_financials(_entry())
        assert out["current_revenue"] == 1610.51        # last FY, not TTM
        assert out["financial_year"] == "FY26"
        assert out["revenue_cagr_3y"] == pytest.approx(0.10)
        assert out["revenue_cagr_5y"] == pytest.approx(0.10)
        assert out["last_operating_margin"] == pytest.approx(0.20)   # after depreciation
        assert out["avg_operating_margin_5y"] == pytest.approx(0.20)
        assert out["total_debt"] == 20000
        assert out["debt_to_equity"] == pytest.approx(0.2)
        assert out["market_cap"] == 945949
        assert out["roe"] == pytest.approx(0.518)
        assert out["promoter_holding"] == pytest.approx(0.7177)
        assert out["promoter_pledge_pct"] is None
        assert out["is_consolidated"] is True

    def test_no_growth_across_standalone_and_consolidated(self):
        entry = _entry()
        entry["raw"]["data"]["profit_and_loss"][0][1] = "Mar 2021\n   \n   (S)"
        out = fc.extract_financials(entry)
        assert out["revenue_cagr_5y"] == 0.0
        assert out["revenue_cagr_3y"] == pytest.approx(0.10)
        assert any("5Y revenue CAGR unavailable" in n for n in out["data_notes"])

    def test_long_year_is_annualised(self):
        entry = _entry()
        entry["raw"]["data"]["profit_and_loss"][0][6] = "Mar 2026\n   \n   15m"
        out = fc.extract_financials(entry)
        assert out["current_revenue"] == pytest.approx(1610.51 * 12 / 15, abs=0.01)
        assert out["revenue_cagr_3y"] == 0.0

    def test_lender_layout(self):
        entry = _entry()
        table = entry["raw"]["data"]["profit_and_loss"]
        table[1][0], table[2][0] = "Revenue", "Financing Profit"
        out = fc.extract_financials(entry)
        assert out["sector"] == "Financial Services"
        assert out["current_revenue"] == 1610.51
        assert out["avg_operating_margin_5y"] == 0.0

    @staticmethod
    def _with_capital(start, end, first_year="Mar 2021"):
        entry = _entry()
        entry["raw"]["data"]["balance_sheet"] = [
            ["Category", first_year, "Mar 2026", "Sep 2026"],
            ["Equity Capital", "10", "10", "10"],
            ["Reserves", str(start - 110), str(end - 110), "9,999"],
            ["Borrowings", "100", "100", "100"],
        ]
        return fc.extract_financials(entry)

    def test_sales_to_capital(self):
        out = self._with_capital(500, 1000)   # revenue 1,000 → 1,610.51
        assert out["sales_to_capital_5y"] == 1.22
        assert out["sales_to_capital_overall"] == 1.61

    @pytest.mark.parametrize("start, end, first_year", [
        (1000, 900, "Mar 2021"),             # capital shrank
        (1000, 1050, "Mar 2021"),            # hardly any new capital
        (500, 1000, "Mar 2021\n (S)"),       # standalone against consolidated
        (500, 1000, "Mar 2022"),             # no balance sheet five years back
    ])
    def test_no_five_year_ratio_when_it_would_mislead(self, start, end, first_year):
        out = self._with_capital(start, end, first_year)
        assert out["sales_to_capital_5y"] == 0.0
        assert out["sales_to_capital_overall"] > 0

    def test_old_results_are_flagged(self):
        entry = _entry()
        entry["raw"]["data"]["profit_and_loss"][0][1:] = [f"Mar {y}" for y in range(2010, 2017)]
        assert any("03/2016" in n for n in fc.extract_financials(entry)["data_warnings"])


class TestFetchNode:
    @pytest.fixture(autouse=True)
    def _other_sources(self, mocker):
        self.yahoo = mocker.patch("dcf.data.yfinance_client.fetch_basic_financials")
        mocker.patch(
            "dcf.data.rbi_client.get_india_market_defaults", return_value={"risk_free_rate": 0.07}
        )

    def test_live_yahoo_values_win(self, cache_dir):
        _save(cache_dir, _entry())
        self.yahoo.return_value = {"current_price": 2700.0, "total_debt": 5.0, "sector": "Tech"}
        raw = node_fetch_data({"ticker": "TCS"})["raw_data"]
        assert (raw["current_market_price"], raw["total_debt"], raw["sector"]) == (2700, 5, "Tech")
        assert raw["data_sources"] == ["fincrux", "yfinance", "rbi"]

    def test_yahoo_blanks_do_not_overwrite_fincrux(self, cache_dir):
        _save(cache_dir, _entry())
        self.yahoo.return_value = {
            "company_name": "TCS", "current_price": 0.0, "total_debt": float("nan"), "sector": "",
        }
        raw = node_fetch_data({"ticker": "TCS"})["raw_data"]
        assert raw["company_name"] == "TATA CONSULTANCY SERV LT"
        assert raw["current_market_price"] == 2614
        assert raw["total_debt"] == 20000

    @responses.activate
    def test_fincrux_failure_is_reported(self):
        responses.get(_URL, status=500)
        self.yahoo.return_value = {"current_price": 2700.0}
        raw = node_fetch_data({"ticker": "TCS"})["raw_data"]
        assert raw["data_sources"] == ["yfinance", "rbi"]
        assert raw["fetch_errors"] == ["fincrux: Fincrux returned HTTP 500."]

    def test_state_choices_reach_the_client(self, mocker):
        fetch = mocker.patch("dcf.data.fincrux_client.fetch_financials", return_value={})
        self.yahoo.return_value = {}
        node_fetch_data({"ticker": "TCS", "consolidated": False, "force_refresh": True})
        fetch.assert_called_once_with("TCS", consolidated=False, force_refresh=True)

    def test_choices_pass_through_run_prefill(self, mocker):
        from dcf.agent.graph import run_prefill
        fetch = mocker.patch("dcf.data.fincrux_client.fetch_financials", return_value={})
        mocker.patch("dcf.data.tavily_client.is_available", return_value=False)
        mocker.patch.dict("os.environ", {"ANTHROPIC_API_KEY": ""})
        self.yahoo.return_value = {}
        run_prefill("TCS", consolidated=False, force_refresh=True)
        fetch.assert_called_once_with("TCS", consolidated=False, force_refresh=True)
