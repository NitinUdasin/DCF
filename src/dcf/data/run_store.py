"""
Saved valuation runs: one JSON file per run in RUNS_FOLDER_PATH (default: data/runs).

A run keeps its results as well as its inputs, so it always shows what was calculated at the
time, even after the engine or the company data has changed.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from dcf.data.data_models import RawFinancialData
from dcf.data.json_file import write_json_atomic
from dcf.engine.sensitivity import ScenarioResult
from dcf.engine.valuation import ValuationResult
from dcf.inputs.input_schema import DCFInputs, ReinvestmentMethod, TerminalValueMethod
from dcf.logger import get_logger

logger = get_logger(__name__)

_DEFAULT_DIR = Path(__file__).resolve().parents[3] / "data" / "runs"


class RunStoreError(Exception):
    """A run could not be saved, loaded or deleted. The message can be shown to the user."""


@dataclass
class SavedRun:
    inputs: DCFInputs
    result: ValuationResult
    scenarios: list[ScenarioResult] = field(default_factory=list)
    sensitivity_df: pd.DataFrame | None = None
    raw_data: RawFinancialData | None = None
    rationale: dict[str, str] = field(default_factory=dict)
    commentary: str = ""
    bull_arguments: list[str] = field(default_factory=list)
    bear_arguments: list[str] = field(default_factory=list)
    run_id: str = ""
    saved_at: str = ""


# ── Conversion ────────────────────────────────────────────────────────────────

def _frame_to_dict(df: pd.DataFrame) -> dict:
    return {
        **df.to_dict("split"), "index_name": df.index.name, "columns_name": df.columns.name,
    }


def _frame_from_dict(data: dict) -> pd.DataFrame:
    df = pd.DataFrame(data["data"], index=data["index"], columns=data["columns"])
    df.index.name, df.columns.name = data["index_name"], data["columns_name"]
    return df


def _inputs_to_dict(inputs: DCFInputs) -> dict:
    return {
        **dataclasses.asdict(inputs),
        "reinvestment_method": inputs.reinvestment_method.value,
        "tv_method": inputs.tv_method.value,
    }


def _known_fields(cls: type, data: dict) -> dict:
    """Ignores fields that a later version of the app has removed."""
    names = {f.name for f in dataclasses.fields(cls)}
    return {k: v for k, v in data.items() if k in names}


def _inputs_from_dict(data: dict) -> DCFInputs:
    return DCFInputs(**{
        **_known_fields(DCFInputs, data),
        "reinvestment_method": ReinvestmentMethod(data["reinvestment_method"]),
        "tv_method": TerminalValueMethod(data["tv_method"]),
    })


def _result_to_dict(result: ValuationResult) -> dict:
    fields = {f.name: getattr(result, f.name) for f in dataclasses.fields(result)}
    return {**fields, "projection_df": _frame_to_dict(result.projection_df)}


def _result_from_dict(data: dict) -> ValuationResult:
    return ValuationResult(**{
        **_known_fields(ValuationResult, data),
        "projection_df": _frame_from_dict(data["projection_df"]),
    })


# ── Files ─────────────────────────────────────────────────────────────────────

def _runs_dir() -> Path:
    configured = (os.getenv("RUNS_FOLDER_PATH") or "").strip()
    return Path(configured) if configured else _DEFAULT_DIR


def _read(run_id: str) -> dict:
    try:
        return json.loads((_runs_dir() / f"{run_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise RunStoreError(f"Run {run_id} can't be read: {e}") from e


def _write(run_id: str, data: dict) -> None:
    try:
        write_json_atomic(_runs_dir() / f"{run_id}.json", data)
    except (OSError, TypeError) as e:
        raise RunStoreError(f"The run could not be saved: {e}") from e


def save_run(run: SavedRun) -> str:
    """Saves a new run and returns its id."""
    now = datetime.now().astimezone()
    ticker = re.sub(r"[^A-Za-z0-9&_-]", "_", run.inputs.ticker)
    run_id = f"{now:%Y%m%d-%H%M%S}_{ticker}_{uuid.uuid4().hex[:4]}"
    _write(run_id, {
        "saved_at": now.isoformat(timespec="seconds"),
        "inputs": _inputs_to_dict(run.inputs),
        "result": _result_to_dict(run.result),
        "scenarios": [
            {
                "name": s.name,
                "inputs": _inputs_to_dict(s.inputs),
                "result": _result_to_dict(s.result),
            }
            for s in run.scenarios
        ],
        "sensitivity": None if run.sensitivity_df is None else _frame_to_dict(run.sensitivity_df),
        "raw_data": run.raw_data.model_dump() if run.raw_data else None,
        "rationale": run.rationale,
        "commentary": run.commentary,
        "bull_arguments": run.bull_arguments,
        "bear_arguments": run.bear_arguments,
    })
    logger.info("Run saved: %s", run_id)
    return run_id


def add_commentary(run_id: str, commentary: str, bull: list[str], bear: list[str]) -> None:
    """Adds the AI commentary, which is generated after the run was saved."""
    _write(run_id, {
        **_read(run_id),
        "commentary": commentary, "bull_arguments": bull, "bear_arguments": bear,
    })
    logger.info("Commentary added to run %s", run_id)


def load_run(run_id: str) -> SavedRun:
    data = _read(run_id)
    try:
        return SavedRun(
            inputs=_inputs_from_dict(data["inputs"]),
            result=_result_from_dict(data["result"]),
            scenarios=[
                ScenarioResult(
                    name=s["name"],
                    inputs=_inputs_from_dict(s["inputs"]),
                    result=_result_from_dict(s["result"]),
                )
                for s in data["scenarios"]
            ],
            sensitivity_df=_frame_from_dict(data["sensitivity"]) if data["sensitivity"] else None,
            raw_data=RawFinancialData(**data["raw_data"]) if data["raw_data"] else None,
            rationale=data["rationale"],
            commentary=data["commentary"],
            bull_arguments=data["bull_arguments"],
            bear_arguments=data["bear_arguments"],
            run_id=run_id,
            saved_at=data["saved_at"],
        )
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        logger.warning("Run %s is damaged: %r", run_id, e)
        raise RunStoreError(f"Run {run_id} is damaged and can't be loaded.") from e


def delete_run(run_id: str) -> None:
    """Deletes a run for good. A run that is already gone is not an error."""
    try:
        (_runs_dir() / f"{run_id}.json").unlink(missing_ok=True)
    except OSError as e:
        raise RunStoreError(f"The run could not be deleted: {e}") from e
    logger.info("Run deleted: %s", run_id)


def list_runs() -> list[dict[str, Any]]:
    """Summaries of all readable runs, newest first."""
    runs = []
    for file in _runs_dir().glob("*.json"):
        try:
            data = _read(file.stem)
            inputs, result = data["inputs"], data["result"]
            runs.append({
                "run_id": file.stem,
                "saved_at": datetime.fromisoformat(data["saved_at"]),
                "ticker": inputs["ticker"],
                "company_name": inputs["company_name"],
                "financial_year": inputs["financial_year"],
                "intrinsic_value": result["intrinsic_value_per_share"],
                "market_price": result["current_market_price"],
                "margin_of_safety": result["margin_of_safety"],
                "wacc": result["wacc"],
                "revenue_growth": inputs["revenue_growth_rate"],
                "operating_margin": inputs["operating_margin"],
                "has_commentary": bool(data["commentary"]),
            })
        except (RunStoreError, KeyError, TypeError, ValueError) as e:
            logger.warning("Skipping unreadable run file %s: %r", file.name, e)
    return sorted(runs, key=lambda r: r["saved_at"], reverse=True)
