"""
Central logging configuration for the DCF Investment Calculator.

Usage in any module:
    from dcf.logger import get_logger
    logger = get_logger(__name__)

Outputs:
  - Console: INFO and above
  - File:    DEBUG and above → logs/dcf.log  (rotating, 5 MB × 3 backups)

Log format:
  2025-01-15 14:23:01 | INFO     | dcf.engine.valuation | Running DCF for TCS
"""

from __future__ import annotations

import logging
import logging.handlers
import os
from pathlib import Path

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_LOG_DIR = Path(__file__).resolve().parents[2] / "logs"  # project_root/logs/
_LOG_FILE = _LOG_DIR / "dcf.log"

_configured = False


def _configure() -> None:
    global _configured
    if _configured:
        return

    root = logging.getLogger("dcf")
    root.setLevel(logging.DEBUG)

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # ── Console handler ───────────────────────────────────────────────────────
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(formatter)
    root.addHandler(console)

    # ── Rotating file handler ─────────────────────────────────────────────────
    try:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            _LOG_FILE,
            maxBytes=5 * 1024 * 1024,   # 5 MB
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except Exception as exc:
        # Non-fatal: if we can't write logs to disk, console logging still works
        root.warning("Could not create log file at %s: %s", _LOG_FILE, exc)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """
    Returns a logger namespaced under 'dcf'.

    Example:
        logger = get_logger(__name__)   # → logging.getLogger("dcf.engine.valuation")
    """
    _configure()
    # Ensure name starts with "dcf." for hierarchy
    if not name.startswith("dcf"):
        name = f"dcf.{name}"
    return logging.getLogger(name)
