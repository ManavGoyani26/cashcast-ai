# CashCast AI — Product & Engineering Brief

> **Independent MVP Notice:** CashCast AI is an independent demonstration project built for Relay Financial's open hiring challenge. It is not an official Relay Financial product and implies no affiliation. All preloaded business datasets are synthetic CAD demonstration data.

---

## Page 1: Product & Business Overview

### The Problem: Lumpy Cash Flow vs. Static Bank Balances
Small businesses with irregular revenue—agencies waiting on milestone retainers, independent contractors billing lumpy projects, and restaurants navigating weekday/weekend swings—cannot run their business off today's bank balance alone. A healthy balance on Monday can turn negative two weeks later when payroll, rent, and quarterly tax remittances collide with a late client invoice.

Conventional dashboards look backward at historical categorization. Business owners need forward-looking answers to three practical questions:
1. **Am I going to run out of money?**
2. **When and why could that happen?**
3. **What can I do about it before it hits?**

### The Solution: Six-Week Cash Weather & Decision Simulation
**CashCast AI** transforms raw transaction and invoice histories into an approachable **six-week (42-day) cash weather forecast** paired with an interactive what-if simulator and a grounded AI copilot.

- **Six-Week Cash Weather Cards:** Translates complex cash-flow distributions into familiar weather indicators (**Sunny `<5%`**, **Partly Cloudy `5–15%`**, **Cloudy `15–30%`**, **Rainy `30–50%`**, **Stormy `>=50%`**), measuring the probability of a negative cash balance on **any day** during each week alongside projected P50 closing cash and the primary risk driver. *(Thresholds are documented product assumptions conditional on the model.)*
- **Estimated Safe-to-Spend:** Computes spendable cash above a configurable minimum reserve and risk tolerance (`conservative` P10, `balanced` P25, `aggressive` P50) across the entire 42-day trough—preventing premature hiring or equipment purchases right before a cash dip.
- **Interactive What-If Simulator:** Lets owners combine seven real-world decisions (hiring staff, losing their largest client, delaying or accelerating invoices, buying equipment, revenue drops, or cutting discretionary spend) or type plain-English questions to see immediate P10/P50/P90 and weather deltas.
- **Grounded AI Financial Copilot:** Explains verified risks and translates natural-language questions into structured scenarios—asking clarifying questions when numeric inputs (e.g., salary or delay days) are missing, and falling back to a deterministic rule-based engine when no Gemini API key is configured.

![CashCast AI Forecast Dashboard](screenshots/forecast_dashboard.png)

### Experiencing the Demo (60-Second Quick Start)
1. Open the app (no login, installation, or API key required); **Northstar Creative Co.** loads immediately with a populated 42-day forecast.
2. Click **Quick Start** in the top bar and trigger any of the three recommended scenarios: **Hire at \$2,800 biweekly**, **Lose largest client**, or **Delay an outstanding invoice by 14 days**.
3. Switch between the Agency, Contractor, and Restaurant demo profiles, or upload session-only CSV files under **Data & Settings**, and click **Reset Demo** anytime.

---

## Page 2: Engineering, Validation & Trust

### System Architecture & Separation of Concerns
CashCast AI separates **financial computation** from **language interpretation**:
- **Frontend (`React`, `TypeScript`, `Vite`, `Tailwind CSS`, `Recharts`):** Stateless UI communicating over JSON/multipart REST endpoints with CSPRNG (`crypto.randomUUID()`) session IDs.
- **Backend (`Python 3.13`, `FastAPI`, `SQLite`, `Pandas`, `NumPy`, `SciPy`):** Hosts the deterministic cash ledger, Monte Carlo simulation engine, weather risk classifier, scenario engine, CSV validator, and Gemini/rule-based copilot.

### Probabilistic Forecasting & Monte Carlo Methodology
- **Zero Double-Counting:** Historical transactions (`<= as_of_date`) determine current cash and calibrate empirical delays and expense patterns; deterministic commitments (`confidence == 1.0`) anchor outflows; open invoices are simulated once per Monte Carlo path using empirical client payment-delay bootstrapping + `scipy.stats.norm` jitter; short-cycle unbilled revenue and variable non-recurring operating expenses are calibrated separately via `scipy.stats.truncnorm`.
- **Reproducibility & Fairness:** Each run executes `>= 1,000` Monte Carlo paths using isolated child RNG streams (`np.random.SeedSequence`), ensuring identical outputs for identical inputs/seeds and paired variance-reduced comparisons across What-If scenarios.
- **No LLM Financial Math:** The Gemini API (`google-genai` structured outputs) never computes balances or probabilities—it only interprets verified engine JSON and validates natural-language scenario specs.

### Automated Tests & 42-Day Holdout Backtest Results
- **Test Suites:** `16/16` backend Pytest tests (opening/closing math, zero-income drawdown, client loss preserving open invoices, CSV validation/deduplication, security bounds, and AI fallback) and `2/2` frontend Vitest tests pass, with a clean `tsc && vite build`.
- **Point-in-Time 42-Day Holdout Backtest** (calibrated on months 1–11, evaluated against actual transactions in the final 42 days vs. a naive historical daily-drift baseline):

| Synthetic Demo Business | CashCast P50 MAE (CAD) | Naive Drift MAE (CAD) | CashCast RMSE (CAD) | P10–P90 Coverage |
|---|---:|---:|---:|---:|
| **Alex Chen Consulting** (`contractor`) | \$1,038.09 | \$3,067.94 | \$1,932.13 *(vs. \$3,626.78)* | 97.6% |
| **Bistro Saint-Laurent** (`restaurant`) | \$1,366.17 | \$3,105.75 | \$1,706.90 *(vs. \$3,662.33)* | 69.0% |
| **Northstar Creative Co.** (`agency`) | \$5,911.87 | \$5,844.98 | \$7,213.89 *(vs. \$8,363.81)* | 71.4% |

### Privacy, Security & Honest Limitations
- **Privacy & Security Controls:** Uploaded CSVs are capped at 2 MB / 5,000 rows, kept strictly in bounded ephemeral session memory (2-hour TTL, never persisted to disk), and require explicit confirmation for recurring-obligation handling on replacement. Non-synthetic client names are redacted (`Client-1`, `Client-2`) before any external Gemini prompt, `GEMINI_API_KEY` stays server-side only (disabled by default), and public endpoints enforce per-IP rate limits and strict input validation.
- **Honest Limitations:** (1) In `Northstar Creative Co.`, invoices both issued and paid inside a future 42-day window cannot be observed at `as_of_date`, keeping P50 MAE close to the naive trend line despite lower RMSE and improved 71.4% interval coverage; (2) businesses with `< 10` transactions or `< 3` paid invoices fall back to prior delay distributions; (3) live Gemini API calls require setting `GEMINI_API_KEY` on the server (unconfigured in local verification).
- **Links:** Repository (`cashcast-ai`) and Live Demo URL will be added once published and deployed.
