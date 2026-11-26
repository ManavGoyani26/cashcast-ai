# CashCast AI — Product Requirements Document (PRD)

## 1. Overview & Vision
**CashCast AI: Your business has a financial forecast, not just a bank balance.**

Small business owners with lumpy, irregular income need to know whether they can afford upcoming financial commitments and how their decisions affect cash survival—not just look at a backward-looking bank balance. CashCast AI delivers an AI-powered, six-week (42-day) cash weather forecast with interactive what-if simulations and plain-language financial insights.

### Core Questions Answered
1. **Am I going to run out of money?**
2. **When and why could that happen?**
3. **What can I do about it?**

## 2. Target Users & Personas (Synthetic Demo Businesses)
All preloaded data uses **CAD** as default currency and is clearly labeled as **Synthetic Demonstration Data** (never real customer data):
1. **Northstar Creative Co.** — Small marketing agency with irregular client retainer/project payments, revenue concentration, and biweekly payroll/rent.
2. **Alex Chen Consulting** — Independent contractor with lumpy milestone-based project revenue, delayed client payments, and quarterly tax/recurring SaaS expenses.
3. **Bistro Saint-Laurent** — Small restaurant with fluctuating daily POS sales (weekday/weekend & seasonal swings), frequent supplier bills, rent, and payroll.

## 3. Functional Requirements

### Module A: Synthetic Business Data
- Reproducible (>=12 months) historical transactions, opening cash balances, client invoices & payment history, recurring/one-time expenses (payroll, rent, taxes, suppliers), delayed payments, revenue concentration, and seasonal fluctuations.

### Module B: Financial Forecasting Engine (42-Day Rolling)
- Deterministic daily balance projection for known obligations and scheduled/confirmed items.
- Probabilistic Monte Carlo simulation (>=1,000 reproducible runs) modeling irregular revenue and payment delays using historical behaviour.
- Avoid double-counting historical transactions, open collectible invoices, and future recurring/unbilled revenue.
- Outputs: daily P10, P50, P90 balances; probability of negative balance (overall & per day/week); earliest potential cash shortage; minimum projected balance; configurable Safe-to-Spend estimate (minimum reserve + risk tolerance).
- **Strict Separation:** No LLM performs financial calculations.

### Module C: Six-Week Cash Weather Forecast
- 6 weekly cards (Week 1–6) with date ranges, projected closing P50 balance, weekly shortfall probability (probability of negative balance on *any* day during that week), weather condition, and primary financial risk driver.
- Initial risk thresholds (documented as product assumptions, conditional on model):
  - **Sunny**: < 5%
  - **Partly cloudy**: 5% to < 15%
  - **Cloudy**: 15% to < 30%
  - **Rainy**: 30% to < 50%
  - **Stormy**: >= 50%

### Module D: What-If Simulation Engine
- Interactive, combinable scenarios without mutating underlying dataset:
  - Hire an employee (salary, start date, cadence)
  - Lose biggest client (effective date; preserves already-collectible issued invoices unless explicitly altered)
  - Delay an invoice payment (invoice/days)
  - Purchase equipment (amount, date)
  - Revenue decline (% change, start date, duration)
  - Reduce discretionary expenses (amount/% reduction, start date, duration)
  - Receive an invoice payment earlier (invoice/days)
- Consistent simulation seeds for apples-to-apples baseline vs. scenario comparison.
- Outputs: baseline vs. simulated paths, delta shortfall probability, delta min projected balance, earliest shortage date, updated weekly weather & safe-to-spend.

### Module E: AI Financial Copilot
- Uses Gemini API with structured outputs to:
  - Explain upcoming risks, primary drivers, and actionable options in plain language.
  - Translate natural-language questions into validated structured scenario parameters (asking for missing parameters rather than inventing them).
- Rule-based deterministic explanation & NL-intent fallback when Gemini API key is missing or unavailable.
- Never executes transactions or presents output as guaranteed financial advice.

### Module F: CSV Data Ingestion
- Downloadable CSV templates for transactions and invoices.
- Upload with schema validation, missing value handling, duplicate detection, date/amount validation, clear error messages, and preview before applying to the active session.
- Session-only storage (no persistence of uploaded data beyond active session unless explicitly authorized).

## 4. Non-Functional & Technical Requirements
- **Stack**: React + Vite + TypeScript + Tailwind CSS + shadcn/ui + Recharts; Python + FastAPI + SQLite + Pandas + NumPy + SciPy; Gemini API (`google-genai`); Pytest + Vitest.
- **Deployment**: Ready for Vercel (frontend) and Render (backend) with `.env.example` and README.
- **Accuracy & Testing**: Backtest forecast against a simple baseline on synthetic holdout data; report real metrics and limitations honestly.
