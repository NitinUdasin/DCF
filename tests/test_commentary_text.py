"""Tests for dcf.agent.commentary_text."""

import pytest

from dcf.agent.commentary_text import split_commentary, tidy_commentary

_TEXT = "## 4. Investment Conclusion\n\nWe rate it **AVOID**, and wait for **₹200**"
_BULL = 'BULL_ARGUMENTS: ["Margin [FY26] is up", "b"]'
_BEAR = 'BEAR_ARGUMENTS: ["c"]'


@pytest.mark.parametrize("lists", [
    f"{_BULL}\n{_BEAR}",
    f"---\n\n```json\n{_BULL}\n```\n\n```json\n{_BEAR}\n```",
    f"---\n```\n{_BULL}\n\n{_BEAR}\n```",
    '**BULL_ARGUMENTS:**\n```json\n["Margin [FY26] is up", "b"]\n```\n'
    '**BEAR_ARGUMENTS:**\n```json\n["c"]\n```',
    '```json\n{\n"BULL_ARGUMENTS": ["Margin [FY26] is up", "b"],\n"BEAR_ARGUMENTS": ["c"]\n}\n```',
])
def test_lists_are_split_off_without_leftovers(lists):
    assert split_commentary(f"{_TEXT}\n\n{lists}") == (_TEXT, ["Margin [FY26] is up", "b"], ["c"])


def test_unreadable_or_missing_lists_keep_the_narrative():
    assert split_commentary(f'{_TEXT}\n\n{_BULL}\nBEAR_ARGUMENTS: ["cut o') == (
        _TEXT, ["Margin [FY26] is up", "b"], []
    )
    assert split_commentary(_TEXT) == (_TEXT, [], [])


def test_tidy_cleans_commentary_saved_by_older_versions():
    assert tidy_commentary(f"{_TEXT}\n\n---\n\n```json\n\n```\n\n```json\n\n```") == _TEXT
    assert tidy_commentary("_AI commentary unavailable._") == "_AI commentary unavailable._"
    assert tidy_commentary("") == ""
