# CashCast AI

**Your business has a financial forecast, not just a bank balance.**

CashCast AI is an AI-powered, six-week (42-day) cash weather forecast and interactive what-if simulator for small businesses with lumpy income (default currency: **CAD**).

> **Live Demo:** https://cashcast-ai.vercel.app  
> **GitHub Repository:** https://github.com/ManavGoyani26/cashcast-ai  
> **Product Brief:** [CashCast_AI_Product_Brief.pdf](docs/CashCast_AI_Product_Brief.pdf) · Editable source: [CashCast_AI_Product_Brief.md](docs/CashCast_AI_Product_Brief.md)  
> **Independence & Data Notice:** Built as an independent portfolio MVP for Relay Financial's open hiring challenge (not an official Relay Financial product and implies no affiliation). All preloaded businesses are **synthetic demonstration datasets** in CAD.

---

## Problem Statement & Target Users

Small businesses with irregular revenue—creative agencies waiting on milestone retainers, independent contractors billing lumpy projects, and neighbourhood restaurants navigating weekday/weekend and seasonal swings—cannot manage cash solely from today's bank balance. A healthy Monday balance can turn negative within weeks when biweekly payroll, rent, and quarterly tax remittances collide with a delayed client payment.

CashCast AI answers three practical questions without requiring financial expertise:
1. **Am I going to run out of money?**
2. **When and why could that happen?**
3. **What can I do about it?**

---

## Key Features

- **Six-Week Cash Weather Forecast:** Translates daily Monte Carlo cash trajectories (`>= 1,000` reproducible runs) into six weekly cards (**Sunny `<5%`**, **Partly Cloudy `5–15%`**, **Cloudy `15–30%`**, **Rainy `30–50%`**, **Stormy `>=50%`**) based on the probability of a negative cash balance on **any day** during that week. *(Weather thresholds are documented product assumptions conditional on the model.)*
- **Estimated Safe-to-Spend:** Calculates spendable cash above a configurable minimum reserve and risk tolerance (`conservative` P10, `balanced` P25, `aggressive` P50) across the full 42-day horizon.
- **Composable What-If Simulator:** Combine seven interactive decisions—hiring an employee, losing the largest client (while preserving already-collectible open invoices), delaying or accelerating an invoice, buying equipment, revenue declines, and discretionary spend cuts—using paired RNG seeds for apples-to-apples comparisons.
- **Grounded AI Financial Copilot:** Explains verified engine numbers in plain language, translates natural-language questions into validated structured scenarios (asking clarifying questions when parameters like salary or delay days are omitted), and falls back cleanly to a deterministic rule-based engine when `GEMINI_API_KEY` is unset.
- **Session-Only CSV Ingestion:** Downloadable CSV templates, schema/type/date validation, duplicate detection, preview-before-apply, recurring-obligation inference/confirmation on replacement, and ephemeral session storage (never written to disk).

---

## Application Screenshots

### Six-Week Cash Weather Forecast & KPIs
![CashCast AI Forecast Dashboard](docs/screenshots/forecast_dashboard.png)

### Interactive What-If Simulator (Baseline vs. Simulated Impact)
![CashCast AI What-If Simulator](docs/screenshots/what_if_simulator.png)

---

## 60-Second Guided Walkthrough

1. **Zero-Setup Launch:** Open the app—no registration, login, or API key is required. **Northstar Creative Co.** loads automatically with a live 42-day forecast.
2. **Try the Quick Start Scenarios:** Click **Quick Start** in the header and run any of the three recommended 1-click scenarios:
   - **Hire an employee at \$2,800 biweekly:** Increases 6-week shortfall risk from `62.8%` to `85.4%` (`+22.6 pp`), drops median minimum cash by `-\$5,600` (to `-\$6,850`), and pulls the earliest shortage 11 days earlier (`2026-12-04`).
   - **Lose largest client (`MapleLeaf Retail Group`):** Preserves the already-issued `\$18,500` open collectible invoice while removing future unbilled retainers/projects, shifting 6-week shortfall risk to `70.2%` (`+7.4 pp`) and reducing Day-42 closing cash by `-\$9,456`.
   - **Delay an outstanding invoice by 14 days:** Pushes 6-week shortfall risk to `98.5%` (`+35.7 pp`) and lowers median minimum cash by `-\$6,398` (to `-\$7,648`).
3. **Compare Businesses & Ask the Copilot:** Switch to **Alex Chen Consulting** (`contractor`) or **Bistro Saint-Laurent** (`restaurant`) in the top dropdown, ask questions in the AI Copilot (shows `Gemini Structured` in live production when `GEMINI_API_KEY` is configured on Render, or `Rule-Based Fallback` locally without a key), or click **Reset Demo** anytime to restore the original synthetic state.

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React + Vite + TypeScript UI\n(Tailwind CSS, Recharts)"] -->|REST JSON & CSV FormData| API["FastAPI Backend\n(Rate Limits, Session Validation)"]
    API --> Store["SQLite Demo Store +\nBounded Ephemeral Session Store"]
    API --> Engine["Deterministic Ledger +\nMonte Carlo Engine (NumPy/SciPy)"]
    Engine --> Risk["Weekly Weather Risk Classifier +\nSafe-to-Spend"]
    Engine --> Sim["Paired-Seed What-If\nScenario Engine"]
    API --> CSV["CSV Validator &\nRecurring Inference"]
    API --> Copilot["AI Copilot\n(Gemini Structured Outputs OR\nRule-Based Fallback)"]
    Engine -.->|"Verified JSON Only\n(No LLM Financial Math)"| Copilot
```

**Strict Separation:** All financial balances, quantiles, and probabilities are computed deterministically/statistically in Python. **No LLM computes financial values.**

---

## Technology Stack

- **Frontend:** React, Vite, TypeScript, Tailwind CSS, Recharts, Lucide Icons, Vitest, Testing Library
- **Backend:** Python `3.13`, FastAPI, Uvicorn, Pydantic, SQLite, Pandas, NumPy, SciPy, Pytest
- **Generative AI:** Google Gemini API (`google-genai`) with Pydantic structured outputs + deterministic rule-based fallback
- **Deployment:** Render (`render.yaml`) and Vercel (`frontend/vercel.json`)

---

## Local Installation & Running

### Prerequisites
- Python `3.11+` (verified on `3.13.5`)
- Node.js `20+` and `npm`

### Windows (PowerShell)
```powershell
# 1. Backend setup
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python.exe -m backend.api.store
copy .env.example .env

# Start FastAPI backend on http://localhost:8000
.\backend\.venv\Scripts\uvicorn.exe backend.api.main:app --reload --port 8000

# 2. In a second terminal, start the frontend on http://localhost:5173
cd frontend
npm install
npm run dev
```

### macOS & Linux (bash/zsh)
```bash
# 1. Backend setup
python3 -m venv backend/.venv
./backend/.venv/bin/python -m pip install -r backend/requirements.txt
./backend/.venv/bin/python -m backend.api.store
cp .env.example .env

# Start FastAPI backend on http://localhost:8000
./backend/.venv/bin/uvicorn backend.api.main:app --reload --port 8000

# 2. In a second terminal, start the frontend on http://localhost:5173
cd frontend
npm install
npm run dev
```

---

## Environment Variables (Placeholders Only)

Copy `.env.example` to `.env` for local overrides (never commit `.env` or real keys):

| Variable | Side | Default / Placeholder | Purpose |
|---|---|---|---|
| `ENVIRONMENT` | Backend | `development` (`production` on Render) | Disables `/docs`, `/redoc`, and verbose errors in production |
| `GEMINI_API_KEY` | Backend | *(empty by default)* | Optional server-side Gemini key; rule-based fallback runs when empty |
| `GEMINI_MODEL` | Backend | `gemini-2.5-flash` | Gemini model ID when `GEMINI_API_KEY` is set |
| `CORS_ORIGINS` | Backend | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed frontend origins |
| `DATABASE_PATH` | Backend | `./data/cashcast_demo.db` | Local SQLite path for synthetic demo businesses |
| `VITE_API_BASE_URL` | Frontend | `http://localhost:8000` | Public backend base URL (no secrets allowed in `VITE_*`) |

---

## Testing Instructions

### Backend Tests (Pytest)
```powershell
# Windows (use ./backend/.venv/bin/python on macOS/Linux)
.\backend\.venv\Scripts\python.exe -m pytest backend/tests -v
```
Runs `16` tests covering opening/closing balance math, zero-income drawdown, negative cash weather classification, delayed invoices without double-counting, client loss preserving open collectible invoices, timed hiring dates, combined reproducible scenarios, variable operating expense calibration, insufficient history fallback, invalid CSVs, duplicate detection, recurring-obligation replacement confirmation, multi-turn copilot clarification, AI API failure fallback, and security bounds / redaction.

### Frontend Tests & Production Build (Vitest + Vite)
```bash
cd frontend
npx vitest run
npm run build
```

---

## Synthetic Holdout Backtest Results

Point-in-time backtesting (`backend/forecasting/backtest.py`) freezes data at `as_of_date - 42 days` and compares CashCast Monte Carlo P50 against a naive historical daily-average drift baseline over the final 42-day holdout window:

| Business | Before MAE (CAD) | Improved Model MAE (CAD) | Naive Drift MAE (CAD) | Improved RMSE (CAD) | Naive RMSE (CAD) | P10–P90 Coverage (Before -> After) |
|---|---:|---:|---:|---:|---:|---:|
| **Alex Chen Consulting** (`contractor`) | \$822.75 | **\$1,038.09** | \$3,067.94 | **\$1,932.13** | \$3,626.78 | 97.6% -> **97.6%** |
| **Bistro Saint-Laurent** (`restaurant`) | \$1,377.51 | **\$1,366.17** | \$3,105.75 | **\$1,706.90** | \$3,662.33 | 71.4% -> **69.0%** |
| **Northstar Creative Co.** (`agency`) | \$7,493.80 | **\$5,911.87** | \$5,844.98 | **\$7,213.89** | \$8,363.81 | 57.1% -> **71.4%** |

---

## Security, Privacy & Responsible AI

- **Server-Side Keys Only:** `GEMINI_API_KEY` is never exposed to frontend code, `VITE_*` env vars, API responses, or compiled JS bundles. Live Gemini is disabled by default.
- **Session Isolation & Bounds:** Browser sessions use CSPRNG `crypto.randomUUID()` IDs validated server-side (`12–64` chars), stored in bounded ephemeral memory (`250` sessions max, `2`-hour TTL, never persisted to disk). CSV uploads are capped at `2 MB` / `5,000` rows.
- **Abuse & Cost Protection:** Public endpoints enforce per-IP sliding-window rate limits (`25/min` and `120/hr` on `/api/copilot`, `15/min` on `/api/upload-csv`, `60/min` on forecast/simulation) and strict string/array length limits.
- **AI Privacy & Grounding:** Live Gemini calls are restricted strictly to synthetic demonstration sessions and disabled by default (`GEMINI_API_KEY` empty). Non-synthetic CSV sessions always run locally via deterministic rule-based fallback (`Client-1`, `Client-2` redaction also enforced in context helpers) so private financial data or raw prompts never leave the server. All outputs carry a non-advisory disclaimer.

---

## Known Limitations

1. **Mid-Window Unbilled Invoices (`Northstar Creative Co.`):** Invoices both issued and collected entirely within a future 42-day window are unobservable at `as_of_date`; while stochastic variable expenses and short-cycle unbilled modeling cut agency MAE by 21% and beat naive RMSE, agency P50 MAE remains slightly above naive drift (`$5,912` vs `$5,845`).
2. **Short History Fallback:** Businesses with `< 10` transactions or `< 3` paid invoices fall back to prior payment-delay assumptions and omit stochastic variable-expense extrapolation.
3. **Single-Instance Memory Store:** Session overrides and rate-limit buckets are process-local (appropriate for a single Render web service; horizontal scaling would require Redis).
4. **Live Gemini Verification:** Live Gemini structured-output mode (`Gemini Structured`) is active and verified on the deployed Vercel + Render app (`https://cashcast-ai.vercel.app`), restricted strictly to synthetic demonstration sessions; local development without `GEMINI_API_KEY` and any non-synthetic CSV session automatically use the deterministic rule-based fallback.

---

## Deployment Instructions

1. **Create GitHub Repository (Private Initially):** Push the repository (`cashcast-ai`) as **private** first, inspect all files on GitHub to confirm no secrets or local artifacts were included, and then switch visibility to **public** when ready.
2. **Deploy Backend on Render:** Create a Render Web Service from [`render.yaml`](render.yaml). Set `ENVIRONMENT=production`, `CORS_ORIGINS` to your Vercel URL (once known), and optionally add `GEMINI_API_KEY` in Render's secret environment variables.
3. **Deploy Frontend on Vercel:** Import `frontend/` in Vercel (using [`frontend/vercel.json`](frontend/vercel.json)), set `VITE_API_BASE_URL` to your Render backend URL, and deploy.
4. **Final Link Update:** Update `CORS_ORIGINS` on Render to match the exact Vercel URL, and add the verified Live Demo URL and GitHub URL to this `README.md` and `docs/CashCast_AI_Product_Brief.md`.
