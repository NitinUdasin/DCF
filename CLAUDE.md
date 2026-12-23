# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a **Damodaran-Style DCF Valuation Calculator** — a financial tool to estimate intrinsic value per share of a company using Free Cash Flow to Firm (FCFF) or Free Cash Flow to Equity (FCFE) models, inspired by Professor Aswath Damodaran's methodology.

The full specification is in `Damodaran_Style_DCF_Calculator_SRS.docx`.

## Intended Tech Stack

- **Runtime**: Python with `uv` as the package manager
- **UI**: Streamlit
- **Data manipulation**: Pandas, NumPy
- **Visualization**: Plotly
- **Data sources**: Yahoo Finance (`yfinance`), Fincrux, NSE/BSE APIs, Moneycontrol, Tavily
- **AI/Agentic**: LLM model for intelligent assistance; workflows are plain sequential calls (`agent/graph.py`). Not LangGraph: Windows Application Control blocks its `meteorjson` library

## Architecture (Planned Modular Structure)

The SRS specifies a separation of concerns across these modules:

| Module | Responsibility |
|---|---|
| **Input** | Accept user inputs: revenue, margins, tax rate, beta, risk-free rate, ERP, debt, shares outstanding |
| **Projection Engine** | Forecast revenue/EBIT/FCFF for 5–10 years with declining growth toward stable rate |
| **Cost of Capital** | CAPM-based Cost of Equity; WACC from capital structure weights |
| **Terminal Value** | Perpetual Growth Model (`TV = FCF(n+1) / (WACC - g)`) or Exit Multiple method |
| **Valuation** | Discount cash flows → Enterprise Value → Equity Value → Intrinsic Value per Share |
| **Sensitivity/Scenario** | Two-variable sensitivity tables (e.g., WACC vs. growth); Bear/Base/Bull scenarios |

## Key Financial Formulas

```
Cost of Equity (CAPM)  = Risk-Free Rate + Beta × Equity Risk Premium
WACC                   = (E/V × Cost of Equity) + (D/V × Cost of Debt × (1 − Tax Rate))
After-tax EBIT         = EBIT × (1 − Tax Rate)
FCFF                   = After-tax EBIT − Reinvestment
Reinvestment           = via Reinvestment Rate OR Sales-to-Capital Ratio
Terminal Value         = FCF(n+1) / (WACC − g)   [g must not exceed Risk-Free Rate]
Margin of Safety       = (Intrinsic Value − Market Price) / Intrinsic Value
```

## Development Commands

Once the project is scaffolded with `uv`:

```bash
# Install dependencies
uv sync

# Run the Streamlit app
uv run streamlit run app.py

# Run tests
uv run pytest

# Run a single test
uv run pytest tests/test_<module>.py::test_<name> -v

# Lint
uv run ruff check .

# Format
uv run ruff format .
```

## Indian Market Parameters

| Parameter | Typical Range / Notes |
|---|---|
| **Risk-Free Rate** | 10-year Indian G-Sec yield (~6.5–7.5%); source: RBI / investing.com |
| **Equity Risk Premium (ERP)** | 7–9% for India (Damodaran's country risk premium + mature market ERP) |
| **Terminal Growth Rate** | 5–7% (aligned with India's long-run nominal GDP growth; must stay below WACC) |
| **Corporate Tax Rate** | 25.17% (22% base + 7% surcharge + 4% cess) for domestic companies under new regime; 34.944% for older regime |
| **Currency** | INR (₹); report monetary values in **Crores** (1 Cr = 10M) |
| **Market Benchmark (Beta)** | Nifty 50 or BSE Sensex |
| **Financial Year** | April 1 – March 31; label years as FY25, FY26, etc. |

## Indian Market Data Sources

- **Fincrux** (`fincrux_client.py`) — primary source for standalone/consolidated P&L, balance sheet, cash flows. Cache first: `DATA_FOLDER_PATH/{SYMBOL}.json`, API only if missing. The folder is shared with InvestmentTopDown, so keep the file format. The API key is in the URL: never log URLs or `requests` exception texts
- **NSE India** (`nsepy` or NSE API) — live/historical price data, beta calculation vs Nifty 50
- **BSE** — alternative price feed; use BSE scrip code where needed
- **yfinance** — supplementary; use `{TICKER}.NS` for NSE or `{TICKER}.BO` for BSE symbols
- **RBI website** — current G-Sec yield (risk-free rate), inflation data (CPI)
- **Moneycontrol / Tavily** — qualitative data, analyst estimates, news

## India-Specific Modelling Notes

- **Standalone vs. Consolidated**: Prefer **consolidated** financials for holding companies and groups (e.g., Tata, Reliance); use standalone when subsidiaries distort the picture.
- **Cyclical sectors** (metals, commodities, PSU banks): Use **average FCF/EBIT over a full business cycle** (5–7 years), not the most recent year.
- **NBFC / Banking stocks**: DCF is less applicable; prefer Dividend Discount Model (DDM) or Excess Return model. Flag this if sector is detected.
- **Capital-heavy sectors** (infra, utilities, real estate): Sales-to-Capital ratio is often more reliable than reinvestment rate.
- **Promoter holding & pledging**: High promoter pledge (>30%) is a qualitative risk flag to surface in output.
- **Minority interest**: Subtract from Enterprise Value when computing Equity Value for consolidated statements.

## Domain Constraints

- Terminal growth rate must be **below WACC** and should not exceed India's long-run nominal GDP growth (~7%)
- For cyclical sector stocks, use **average FCF** over a full cycle rather than last-year FCF
- Financial outputs should be rounded to 2 decimal places; large numbers expressed in Crores (₹ Cr)
- Calculation time target: under 1 second
