# CashCast AI — Implementation Plan

## Phase 1: Foundation
- [x] Inspect workspace and runtimes (Python 3.13, Node 22, npm 10, Git).
- [x] Initialize `.gitignore`, `.env.example`, backend venv & Python dependencies, and frontend Vite + React + TS + Tailwind + shadcn/ui setup.
- [x] Design canonical Pydantic schemas (`backend/api/schemas.py`) and SQLite demo store.
- [x] Build deterministic, reproducible synthetic data generator (`data/synthetic/` + generator module) for 3 CAD businesses (12+ months history + open invoices + recurring schedules) and CSV templates (`data/templates/`).
- [x] Verify Phase 1 with smoke tests on synthetic data integrity.

## Phase 2: Financial Intelligence
- [x] Implement deterministic cash flow ledger & known obligations (`backend/forecasting/deterministic.py`).
- [x] Implement Monte Carlo forecasting engine (`backend/forecasting/engine.py`) using SciPy/NumPy with >=1,000 reproducible runs, P10/P50/P90, daily negative probability, minimum balance, earliest shortage, and safe-to-spend calculation.
- [x] Implement weekly weather risk classifier (`backend/risk/weather.py`) using any-day-in-week negative cash probability.
- [x] Implement composable What-If scenario engine (`backend/scenarios/engine.py`) with paired seeds and non-mutating clones.
- [x] Implement synthetic holdout backtesting script/test comparing CashCast Monte Carlo vs. naive historical-average baseline.
- [x] Write comprehensive Pytest suite (`backend/tests/`) covering all required financial edge cases.

## Phase 3: Frontend
- [x] Build weather-inspired, accessible fintech UI with Tailwind + shadcn/ui + Recharts.
- [x] Main Forecast Screen: Cash balance, Safe-to-Spend card, 6-week Cash Weather cards, primary risk callout, recommended actions, expandable P10/P50/P90 trajectory chart & daily ledger.
- [x] What-If Simulator: Preset scenario cards, editable parameters, combinable scenario list, natural-language input, baseline vs. simulated chart & KPI deltas, reset button.
- [x] Data Management drawer/tab: Demo business switcher, forecast assumptions (min reserve, risk tolerance), CSV upload with preview & validation.
- [x] Connect frontend to FastAPI backend endpoints via typed API client.

## Phase 4: AI & Data Ingestion
- [x] Implement CSV ingestion & validation module (`backend/ingestion/csv_loader.py`) with duplicate detection, error reporting, and session-scoped storage.
- [x] Implement Gemini API structured-output copilot (`backend/ai/copilot.py`) with strict parameter validation, clarifying questions for missing parameters, and rule-based deterministic fallback.
- [x] Wire AI Copilot panel into frontend (contextual explanations, suggested questions, NL-to-scenario application).
- [x] Add Pytest tests for CSV validation, duplicates, and AI fallback behaviour, plus Vitest component/logic tests.

## Phase 5: Validation and Deployment
- [x] Run full Pytest and Vitest suites plus frontend production build.
- [x] Verify mobile and desktop usability (live browser QA + responsive polish).
- [x] Add deployment configuration (`render.yaml`, `frontend/vercel.json`, CORS env vars).
- [x] Write complete `README.md` with local setup, assumptions, backtest results, and limitations.
