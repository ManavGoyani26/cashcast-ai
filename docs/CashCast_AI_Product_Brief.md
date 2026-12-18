# CashCast AI — Product & Engineering Brief

**Live Application:** https://cashcast-ai.vercel.app  
**GitHub Repository:** https://github.com/ManavGoyani26/cashcast-ai  

> **Independent Challenge Submission:** CashCast AI was built as an independent MVP for Relay Financial's open hiring challenge. It is not an official Relay Financial product and implies no affiliation. All preloaded businesses represent synthetic CAD demonstration data.

---

## 1. Problem, Solution & Product Experience

### Problem Statement
Small business owners with lumpy, irregular income frequently make hiring, purchasing, and spending decisions from a single backward-looking number: today's bank balance. A balance that looks healthy on Monday can turn negative within weeks when fixed commitments—biweekly payroll, studio or commercial rent, and quarterly tax remittances—collide with delayed client payments or seasonal revenue dips.

Traditional accounting and banking dashboards summarize past transactions rather than helping owners evaluate upcoming decisions. When a single anchor client represents 40–60% of revenue and routinely pays two weeks past due, a minor collection delay or unplanned expense can trigger overdrafts, missed payroll, or emergency borrowing before an owner sees the crunch coming.

### Proposed Solution: A Financial Forecast, Not Just a Bank Balance
**CashCast AI** gives small business owners an approachable, forward-looking **six-week (42-day) cash weather forecast**. Instead of forcing non-finance founders to interpret raw spreadsheets or statistical distributions, CashCast translates cash-flow uncertainty into familiar daily and weekly weather indicators, clear downside bounds, and plain-language decision support.

### Core Capabilities
- **Six-Week Probabilistic Cash Weather Forecast:** Translates 1,000+ Monte Carlo trajectories into six weekly cards (**Sunny `<5%`**, **Partly Cloudy `5–15%`**, **Cloudy `15–30%`**, **Rainy `30–50%`**, **Stormy `>=50%`**), measuring the probability of a negative balance on *any day* of that week alongside P50 closing cash and the primary risk driver. *(Weather thresholds are product assumptions conditional on the model.)*
- **Estimated Safe-to-Spend:** Calculates how much cash sits safely above a configurable minimum reserve and risk tolerance (`conservative` P10, `balanced` P25, `aggressive` P50) across the full 42-day horizon.
- **Interactive What-If Simulations:** Lets owners combine seven decisions—hiring staff, losing their largest client, delaying or accelerating an invoice, purchasing equipment, revenue declines, and discretionary spend cuts—using paired RNG seeds for consistent baseline-vs-scenario comparisons.
- **Natural-Language Financial Copilot (Gemini + Fallback):** Explains verified forecast metrics and translates plain-English questions into structured scenarios using Google Gemini structured outputs, asking clarifying questions when required parameters are omitted and falling back locally to a deterministic rule-based engine whenever Gemini is unavailable or non-synthetic CSV data is active.
- **Multi-Business Demo Profiles & CSV Ingestion:** Includes three synthetic CAD profiles (marketing agency, independent contractor, and neighbourhood restaurant) plus session-only CSV upload with schema validation, duplicate detection, preview, and recurring-obligation safeguards.

![CashCast AI Deployed Forecast Dashboard](screenshots/forecast_dashboard.png)

---

## 2. Implementation, Business Value & Validation

### Real-World Use Case: Northstar Creative Co. (Hiring at CAD 2,800 Biweekly)
Consider **Northstar Creative Co.**, a small marketing agency holding **CAD 17,200** in cash as of November 25, 2026 (`CAD 8,000` minimum reserve, `balanced` P25 tolerance). Although today's balance appears comfortable, **MapleLeaf Retail Group** accounts for ~52% of tracked revenue and historically pays late, while rent (`CAD 3,800`), biweekly payroll (`CAD 9,400`), and quarterly GST/HST (`CAD 6,200`) hit over the next four weeks.

When the owner evaluates hiring a new team member at **CAD 2,800 biweekly** starting December 2, CashCast AI produces these verified results:

| Metric (42-Day Horizon) | Baseline Forecast | Simulated (+CAD 2,800 Biweekly Hire) | Impact / Delta |
|---|---:|---:|---:|
| **6-Week Shortfall Probability** | 62.8% | **85.4%** | **+22.6 pp** |
| **Median Minimum Cash (P50)** | -CAD 1,250 | **-CAD 6,850** | **-CAD 5,600** |
| **Estimated Safe-to-Spend** | CAD 0 | **CAD 0** | Unchanged (above CAD 8k reserve) |
| **Day-42 Closing Cash (P50)** | CAD 11,447 | **CAD 3,047** | **-CAD 8,400** |
| **Earliest Potential Shortage** | 2026-12-15 | **2026-12-04** | **11 days earlier** |

**What the owner learns:** Even before the hire, Safe-to-Spend is **CAD 0** because mid-December payroll and tax outflows already create a 62.8% chance of dipping below zero if MapleLeaf pays late. Adding CAD 2,800 biweekly pulls the earliest cash crunch forward by **11 days** to December 4 and turns Week 3 from Cloudy (`26.7%`) to Stormy (`55.1%`). Rather than hiring immediately and getting caught short, the owner can use the simulator to see that accelerating the open MapleLeaf invoice or deferring the start date until January eliminates the immediate crunch.

### Technical Architecture
- **Frontend (`React`, `TypeScript`, `Vite`, `Tailwind CSS`, `Recharts` on Vercel):** Renders the weather cards, P10–P90 uncertainty fan chart, interactive What-If controls, Quick Start guide, and Copilot rail using CSPRNG `crypto.randomUUID()` session IDs.
- **Backend (`Python 3.13`, `FastAPI`, `SQLite`, `Pandas`, `NumPy`, `SciPy` on Render):** Hosts the deterministic ledger, reproducible Monte Carlo engine (`>= 1,000` paths via isolated `np.random.SeedSequence` child streams), empirical payment-delay bootstrapping, truncated-normal (`scipy.stats.truncnorm`) POS/unbilled revenue and variable operating expense calibration, and CSV validation.
- **Strict LLM Boundary:** **No LLM computes financial values.** Gemini (`google-genai` structured outputs) receives only pre-computed JSON metrics and validates natural-language scenario specs, backed by a deterministic rule-based parser and explainer fallback.

### Validation, Security & Responsible AI
- **Automated Verification:** `16/16` backend Pytest tests (balance math, zero-income drawdown, client loss preserving collectible open invoices, CSV validation/deduplication, security bounds, and AI fallback), `2/2` frontend Vitest tests, clean `tsc && vite build`, `pip-audit` (`0` vulnerabilities), `npm audit` (`0` vulnerabilities), and `Gitleaks` scan (`0` real secrets).
- **42-Day Synthetic Holdout Backtest:** Point-in-time backtests freeze history at `as_of_date - 42d` and compare CashCast P50 against a naive historical daily-drift baseline:

| Synthetic Business (42-Day Holdout) | CashCast P50 MAE | Naive Drift MAE | CashCast RMSE | Naive RMSE | P10–P90 Coverage |
|---|---:|---:|---:|---:|---:|
| **Alex Chen Consulting** (`contractor`) | CAD 1,038.09 | CAD 3,067.94 | CAD 1,932.13 | CAD 3,626.78 | 97.6% |
| **Bistro Saint-Laurent** (`restaurant`) | CAD 1,366.17 | CAD 3,105.75 | CAD 1,706.90 | CAD 3,662.33 | 69.0% |
| **Northstar Creative Co.** (`agency`) | CAD 5,911.87 | CAD 5,844.98 | CAD 7,213.89 | CAD 8,363.81 | 71.4% |

- **Privacy & Responsible AI:** `GEMINI_API_KEY` stays strictly server-side on Render. Live Gemini calls are **restricted exclusively to synthetic demo sessions**; any session using uploaded CSV data forces local rule-based processing (and context helpers redact client names). Forecasts are explicitly labeled as conditional probabilistic estimates, not guaranteed financial advice.

---

## 3. Limitations, Relay Ecosystem Concept & Reviewer Walkthrough

### Honest Limitations & Future Opportunities
1. **Mid-Window Unbilled B2B Invoices:** In `Northstar Creative Co.`, invoices both issued and collected inside a future 42-day window cannot be observed at `as_of_date`, keeping agency P50 MAE slightly above naive drift (`CAD 5,912` vs. `CAD 5,845`) even though RMSE (`CAD 7,214` vs. `CAD 8,364`) and 80% interval coverage (`71.4%`) improved substantially.
2. **Short History Fallback & Single-Instance Memory:** Businesses with `< 10` transactions or `< 3` paid invoices fall back to prior delay assumptions; session CSV overrides and rate-limit buckets are process-local in memory (2-hour TTL, 250-session cap).
3. **Free-Tier Cold Starts:** Render's free tier sleeps after inactivity; the frontend detects slow initial responses and shows a calm cold-start notice with a retry action.
4. **Future Engineering Opportunities:** Multi-currency FX cash buffers, exact numerical solving for Safe-to-Spend when early inflows precede a mid-horizon trough, and persistent encrypted user workspaces.

### Future Concept: Potential Integration with Relay's Banking Ecosystem
*(Presented strictly as a future product concept; no current integration or affiliation exists.)*  
In a live business banking platform like Relay, CashCast AI's forecasting engine could sit directly atop **multi-account checking/reserve structures** and **accounts payable/receivable workflows**:
- **Dedicated Tax & Payroll Vault Guardrails:** Automatically import scheduled Relay ACH/bill-pay commitments and tax-vault balances as deterministic obligations and reserve floors.
- **Real-Time Weather Alerts on Outgoing Transfers:** Surface a non-blocking Safe-to-Spend check before initiating large vendor wires or payroll increases.
- **Receivables Acceleration Prompts:** Detect when an overdue invoice pushes Week 3–4 into Rainy/Stormy territory and suggest reminder workflows or early-payment options.

### Concise Reviewer Walkthrough (60 Seconds)
1. Open **https://cashcast-ai.vercel.app** — no login or API key required (if Render is waking from sleep, wait ~20–40s on first load).
2. Review **Northstar Creative Co.**'s Current Cash, Safe-to-Spend, 6 weekly Cash Weather cards, and the P10–P90 trajectory chart.
3. Click **Quick Start** in the header and run any of the three one-click scenarios (Hire at `$2,800` biweekly, Lose largest client, Delay invoice 14 days).
4. Ask a question in the **AI Financial Copilot** (`Gemini Structured` badge active on synthetic sessions), switch to **Alex Chen Consulting** or **Bistro Saint-Laurent**, or test CSV validation in **Data & Settings** and click **Reset Demo** anytime.
