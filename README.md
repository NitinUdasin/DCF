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
| `SCREENER_SESSION_ID` | Authenticated Screener.in access (higher rate limits) | Optional |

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
├── data/         — Screener.in scraper, yfinance client, RBI G-Sec, Tavily
├── agent/        — LangGraph pre-fill + commentary graphs (Claude claude-sonnet-4-6)
└── ui/           — Streamlit pages and components
```

**Data flow:** Ticker → Screener.in + yfinance + RBI (concurrent) → LangGraph AI suggestions → User confirms assumptions → `run_dcf_valuation()` → Results + Sensitivity + AI Commentary
