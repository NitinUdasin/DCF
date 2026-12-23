# DCF Investment Calculator — Indian Stock Market

Damodaran-Style DCF Valuation Calculator for NSE/BSE-listed Indian stocks.

## Setup

Requires Python 3.11+ and [uv](https://github.com/astral-sh/uv).

```bash
# Install dependencies
uv sync

# Install dev dependencies (for tests/linting)
uv sync --extra dev

# Copy and configure API keys
cp .env.example .env
# Edit .env — add ANTHROPIC_API_KEY and TAVILY_API_KEY

# Run the app
uv run streamlit run app.py
```

## API Keys

| Key | Purpose | Required? |
|---|---|---|
| `ANTHROPIC_API_KEY` | AI input suggestions + commentary (Claude claude-sonnet-4-6) | Optional |
| `TAVILY_API_KEY` | Web search for qualitative company/sector data | Optional |
| `FINCRUX_API_KEY` | Financial statements for companies not in the data folder yet | Needed for new companies |

Other settings: `FINCRUX_BASE_URL` (default `https://api.fincrux.org`) and `DATA_FOLDER_PATH`, the statements cache
(default `data/fincrux`). A company with a `SYMBOL.json` there is read from it, whatever its age; otherwise it is
downloaded from Fincrux and saved. **Download latest data** on the first page replaces the saved file. Standalone
statements are kept in a `standalone` sub-folder.

Every valuation is saved as a JSON file in `RUNS_FOLDER_PATH` (default `data/runs`, not in git) with its inputs,
company data, results, scenarios, sensitivity table and AI commentary. The **Saved Runs** page loads one again
or deletes it.

The app works without any API keys in **manual input mode**.

## Development

```bash
# Run all tests
uv run pytest

# Run a single test
uv run pytest tests/test_valuation.py::TestRunDcfValuation::test_completes_under_one_second -v

# Lint
uv run ruff check .

# Format
uv run ruff format .
```

## Architecture

See `CLAUDE.md` for full architecture documentation.

**Module layout:**
```
src/dcf/
├── inputs/       — DCFInputs dataclass (central data contract) + validators
├── engine/       — Pure financial calculation functions (no I/O)
├── data/         — Fincrux client + file cache, yfinance client, RBI G-Sec, Tavily
├── agent/        — Pre-fill + commentary workflows (Claude claude-sonnet-4-6)
└── ui/           — Streamlit pages and components
```

**Data flow:** Ticker → Fincrux (cache first) + yfinance + RBI (concurrent) → AI suggestions → User confirms assumptions → `run_dcf_valuation()` → Results + Sensitivity + AI Commentary
