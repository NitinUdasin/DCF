"""Tests for dcf.data.rbi_client. HTTP mocked with `responses`; cache in tmp_path."""

import json
from datetime import UTC, date, datetime, timedelta

import pytest
import requests
import responses

from dcf.data import rbi_client as rbi

_TODAY = date.today()
_TEN_YEARS = _TODAY.year + 10


def _page(value="7.2825", year=_TEN_YEARS, as_of=_TODAY):
    """The box as RBI publishes it, with the call-rate date just before it."""
    return f"""
    <table><tr><th>Call Rates</th><td>: 4.80% - 6.35% *</td></tr></table>
    <p>* as on January 01, 2020</p>
    <h3>Government Securities Market</h3>
    <table>
      <tr><th>6.53% GS {year - 5}</th><td>: 7.1504% #</td></tr>
      <tr><th>
            6.94% GS {year}
      </th><td>: {value}% #</td></tr>
      <tr><th>7.06% GS {year + 5}</th><td>: 7.4282% #</td></tr>
      <tr><th>91 day T-bills</th><td>: 6.1342%*</td></tr>
    </table>
    <p>* cut-off at the last auction</p><p># as on {as_of:%B %d, %Y}</p>
    """


@pytest.fixture(autouse=True)
def cache_file(tmp_path, monkeypatch):
    file = tmp_path / "data" / "gsec.json"
    monkeypatch.setattr(rbi, "_CACHE_FILE", file)
    return file


def _save(file, *, fetched_ago, as_of_ago=timedelta(0)):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({
        "value": 0.0711, "source": "RBI", "as_of": (_TODAY - as_of_ago).isoformat(),
        "fetched_at": (datetime.now(UTC) - fetched_ago).isoformat(),
    }), encoding="utf-8")


@responses.activate
def test_reads_the_ten_year_bond_and_reuses_it():
    responses.get(rbi._RBI_URL, body=_page())
    first = rbi.fetch_gsec()
    assert (first.value, first.source, first.as_of) == (0.072825, "RBI", _TODAY.isoformat())
    assert rbi.fetch_gsec() == first
    assert len(responses.calls) == 1


@responses.activate
def test_refreshes_after_a_day(cache_file):
    _save(cache_file, fetched_ago=timedelta(hours=25))
    responses.get(rbi._RBI_URL, body=_page())
    assert rbi.fetch_gsec_yield() == 0.072825


@pytest.mark.parametrize("reply", [
    {"body": requests.ConnectionError("down")},
    {"status": 503},
    {"body": "<html>new layout</html>"},
    {"body": _page(value="72.8")},
    {"body": _page(year=_TEN_YEARS + 3)},
    {"body": _page(as_of=_TODAY - timedelta(days=60))},
])
@responses.activate
def test_unusable_page_gives_the_last_value_or_the_marked_default(cache_file, reply):
    responses.get(rbi._RBI_URL, **reply)
    fallback = rbi.fetch_gsec()
    assert fallback.value == rbi.GSEC_FALLBACK_YIELD
    assert fallback.as_of == ""
    assert "not a market rate" in fallback.source
    assert not cache_file.exists()

    _save(cache_file, fetched_ago=timedelta(days=5), as_of_ago=timedelta(days=5))
    last = rbi.fetch_gsec()
    assert last.value == 0.0711
    assert "last saved" in last.source

    _save(cache_file, fetched_ago=timedelta(days=40), as_of_ago=timedelta(days=40))
    assert rbi.fetch_gsec().value == rbi.GSEC_FALLBACK_YIELD


@responses.activate
def test_damaged_cache_is_ignored(cache_file):
    cache_file.parent.mkdir()
    cache_file.write_text('{"value": 1}', encoding="utf-8")
    responses.get(rbi._RBI_URL, body=_page())
    assert rbi.get_india_market_defaults()["risk_free_rate"] == 0.072825
