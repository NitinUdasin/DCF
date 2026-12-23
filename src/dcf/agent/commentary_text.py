"""Splits Claude's commentary reply into the narrative and the bull/bear arguments."""

from __future__ import annotations

import json
import re

_LABEL = re.compile(r"(BULL|BEAR)[_ ]ARGUMENTS\b", re.IGNORECASE)
# A line with only markup: a code fence, a divider, or stray heading/bold/JSON characters
_MARKUP_LINE = re.compile(r"\s*(?:`{3,}\s*\w*|[-*_#\"{}\s]*)\s*")


def tidy_commentary(text: str) -> str:
    """Removes trailing lines that hold only markup, which show up as empty boxes and gaps."""
    lines = text.splitlines()
    while lines and _MARKUP_LINE.fullmatch(lines[-1]):
        lines.pop()
    return "\n".join(lines).strip()


def split_commentary(text: str) -> tuple[str, list[str], list[str]]:
    """
    Returns (narrative, bull arguments, bear arguments).

    The lists follow the narrative, with or without a code block around them, so the narrative
    ends at the first label. A list that can't be read comes back empty.
    """
    labels = list(_LABEL.finditer(text))
    arguments: dict[str, list[str]] = {"BULL": [], "BEAR": []}
    for i, label in enumerate(labels):
        end = labels[i + 1].start() if i + 1 < len(labels) else len(text)
        start = text.find("[", label.end(), end)
        if start < 0:
            continue
        try:
            items, _ = json.JSONDecoder().raw_decode(text, start)
        except ValueError:
            continue
        arguments[label.group(1).upper()] = [str(item) for item in items]

    narrative = text[: labels[0].start()] if labels else text
    return tidy_commentary(narrative), arguments["BULL"], arguments["BEAR"]
