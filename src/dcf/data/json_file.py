"""Safe JSON file writing."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def write_json_atomic(file: Path, data: dict) -> None:
    """Writes via a temporary file, so a reader never sees a half-written one. Raises OSError."""
    file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=file.parent, suffix=".tmp", delete=False
    ) as tmp:
        try:
            json.dump(data, tmp, ensure_ascii=False, indent=2)
        except BaseException:
            tmp.close()
            Path(tmp.name).unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp.name, file)
    except OSError:
        Path(tmp.name).unlink(missing_ok=True)
        raise
