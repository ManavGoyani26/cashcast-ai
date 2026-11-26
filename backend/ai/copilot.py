from __future__ import annotations

import json
import os
import re
from datetime import date, timedelta
from typing import Optional
from pydantic import BaseModel, Field

from backend.api.schemas import (
    CopilotResponse,
    ForecastResult,
    ScenarioComparisonResult,
    ScenarioSpec,
)


class _GeminiCopilotSchema(BaseModel):
    answer: str = Field(description="Plain-language explanation grounded strictly in provided forecast metrics.")
    key_drivers: list[str] = Field(description="Main drivers of projected cash balances or shortfall risk.")
    recommended_actions: list[str] = Field(description="Concrete, non-advisory cash management options.")
    suggested_scenarios: list[ScenarioSpec] = Field(
        default_factory=list,
        description="Structured scenarios parsed from the user's question ONLY if all required numeric parameters were provided.",
    )
    needs_clarification: bool = Field(
        default=False,
        description="True if the user wants to simulate a scenario but omitted required numeric parameters like salary, equipment cost, or delay days.",
    )
    clarification_question: Optional[str] = Field(
        default=None,
        description="Specific question asking the user for missing scenario parameters.",
    )


def _validate_scenario_parameters(scenarios: list[ScenarioSpec], question: str) -> tuple[bool, Optional[str]]:
    """Ensure LLM or parser did not invent missing numeric parameters when user asked a what-if."""
    q = question.lower()
    has_number = bool(re.search(r"\d", q))

    for sc in scenarios:
        if sc.type == "hire_employee" and (sc.amount is None or sc.amount <= 0 or not has_number):
            return (
                True,
                "To simulate hiring an employee accurately, what is the recurring pay amount in CAD (e.g., CAD 2,500 biweekly or CAD 5,000 monthly) and target start date?",
            )
        if sc.type == "purchase_equipment" and (sc.amount is None or sc.amount <= 0 or not has_number):
            return (
                True,
                "How much would the equipment cost in CAD, and when do you plan to make the purchase?",
            )
        if sc.type == "delay_invoice" and (sc.delay_days is None or sc.delay_days <= 0 or not has_number):
            return (
                True,
                "How many days late should I simulate the invoice payment (for example, 14 or 21 days late)?",
            )
        if sc.type == "revenue_decline" and (sc.percent_change is None or sc.percent_change <= 0 or not has_number):
            return (
                True,
                "What percentage revenue decline (e.g., 20%) and duration (e.g., 30 days) would you like to simulate?",
            )
    return False, None


def _parse_question_rule_based(
    question: str,
    as_of: date,
) -> tuple[list[ScenarioSpec], bool, Optional[str]]:
    """Rule-based NL-to-scenario parser with strict missing-parameter checks."""
    q = question.lower().strip()
    if not q:
        return [], False, None

    # Extract dollar amounts or percentages or durations
    money_match = re.search(r"\$?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?", q)
    pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", q)
    weeks_match = re.search(r"(\d+)\s*week", q)
    days_match = re.search(r"(\d+)\s*day", q)

    def _extract_amount() -> Optional[float]:
        # Avoid matching "week 4" as dollar amount
        cleaned = re.sub(r"week\s*\d+", "", q)
        m = re.search(r"(?:\$|cad\s*)(\d[\d,]*(?:\.\d+)?)\s*(k)?|\b(\d[\d,]{2,}(?:\.\d+)?)\s*(k)?", cleaned)
        if not m:
            return None
        num_str = m.group(1) or m.group(3)
        k_flag = m.group(2) or m.group(4)
        val = float(num_str.replace(",", ""))
        if k_flag:
            val *= 1000.0
        return val

    if "hire" in q or "employee" in q or "staff" in q:
        amt = _extract_amount()
        if amt is None:
            return (
                [],
                True,
                "What is the employee's pay amount in CAD (e.g., CAD 2,500 biweekly or CAD 5,000 monthly) and start date?",
            )
        cadence = "monthly" if "month" in q else "biweekly"
        return (
            [
                ScenarioSpec(
                    type="hire_employee",
                    amount=amt,
                    start_date=as_of + timedelta(days=7),
                    cadence=cadence,
                    label="New Hire",
                )
            ],
            False,
            None,
        )

    if "biggest client" in q or ("client" in q and ("leave" in q or "lose" in q or "lost" in q)):
        return (
            [
                ScenarioSpec(
                    type="lose_biggest_client",
                    start_date=as_of + timedelta(days=1),
                    label="Lose Biggest Client",
                )
            ],
            False,
            None,
        )

    if ("late" in q or "delay" in q) and ("invoice" in q or "client" in q or "pay" in q):
        delay_days = None
        if weeks_match:
            delay_days = int(weeks_match.group(1)) * 7
        elif days_match:
            delay_days = int(days_match.group(1))
        if delay_days is None:
            return (
                [],
                True,
                "How many days or weeks late would the client pay (for example, 21 days or 3 weeks)?",
            )
        return (
            [
                ScenarioSpec(
                    type="delay_invoice",
                    delay_days=delay_days,
                    label=f"Invoice Delayed {delay_days}d",
                )
            ],
            False,
            None,
        )

    if ("early" in q or "earlier" in q or "accelerate" in q) and ("invoice" in q or "pay" in q):
        days_early = None
        if weeks_match:
            days_early = int(weeks_match.group(1)) * 7
        elif days_match:
            days_early = int(days_match.group(1))
        else:
            days_early = 7
        return (
            [
                ScenarioSpec(
                    type="accelerate_invoice",
                    days_earlier=days_early,
                    label=f"Invoice Collected {days_early}d Earlier",
                )
            ],
            False,
            None,
        )

    if "equipment" in q or ("buy" in q and ("machine" in q or "laptop" in q or "gear" in q or "$" in q)):
        amt = _extract_amount()
        if amt is None:
            return (
                [],
                True,
                "How much does the equipment cost in CAD, and on what date would you purchase it?",
            )
        return (
            [
                ScenarioSpec(
                    type="purchase_equipment",
                    amount=amt,
                    start_date=as_of + timedelta(days=3),
                    label="Equipment Purchase",
                )
            ],
            False,
            None,
        )

    if ("revenue" in q or "sales" in q) and ("drop" in q or "decline" in q or "down" in q or "fall" in q):
        if not pct_match:
            return (
                [],
                True,
                "What percentage revenue decline (e.g., 20%) should I simulate?",
            )
        pct = min(100.0, float(pct_match.group(1)))
        dur = int(days_match.group(1)) if days_match else (int(weeks_match.group(1)) * 7 if weeks_match else 42)
        return (
            [
                ScenarioSpec(
                    type="revenue_decline",
                    percent_change=pct,
                    start_date=as_of + timedelta(days=1),
                    duration_days=dur,
                    label=f"{pct:.0f}% Revenue Decline",
                )
            ],
            False,
            None,
        )

    if ("cut" in q or "reduce" in q or "save" in q) and ("expense" in q or "discretionary" in q or "spend" in q):
        pct = float(pct_match.group(1)) if pct_match else None
        amt = _extract_amount() if pct is None else None
        if pct is None and amt is None:
            return (
                [],
                True,
                "By what percentage (e.g., 50%) or monthly CAD amount would you like to reduce discretionary expenses?",
            )
        return (
            [
                ScenarioSpec(
                    type="reduce_discretionary",
                    percent_change=pct,
                    amount=amt,
                    start_date=as_of + timedelta(days=1),
                    duration_days=42,
                    label="Reduce Discretionary Spend",
                )
            ],
            False,
            None,
        )

    return [], False, None


def _rule_based_explanation(
    forecast: ForecastResult,
    comparison: Optional[ScenarioComparisonResult],
    question: Optional[str],
) -> CopilotResponse:
    q = (question or "").strip()
    as_of = forecast.as_of_date
    suggested: list[ScenarioSpec] = []
    needs_clarification = False
    clarification_q: Optional[str] = None

    if q:
        suggested, needs_clarification, clarification_q = _parse_question_rule_based(q, as_of)

    s = forecast.summary
    riskiest = max(forecast.weekly_weather, key=lambda w: w.shortfall_probability)
    drivers: list[str] = []

    if riskiest.primary_risk:
        drivers.append(
            f"Week {riskiest.week_number} ({riskiest.start_date} to {riskiest.end_date}): {riskiest.primary_risk}."
        )
    if forecast.biggest_client_name and forecast.biggest_client_share >= 0.35:
        drivers.append(
            f"Revenue concentration: {forecast.biggest_client_name} accounts for {forecast.biggest_client_share:.0%} of historical revenue."
        )
    if forecast.open_invoices:
        top_inv = max(forecast.open_invoices, key=lambda i: i.amount)
        drivers.append(
            f"Largest open invoice: {top_inv.client_name} for CAD {top_inv.amount:,.0f} (due {top_inv.due_date.isoformat()}, status: {top_inv.status})."
        )
    if not drivers:
        drivers.append("Cash trajectory is driven by scheduled recurring outflows vs. baseline collections.")

    # Question-specific grounded answer
    ql = q.lower()
    week_match = re.search(r"week\s*([1-6])", ql)

    if needs_clarification and clarification_q:
        answer = (
            f"Right now your cash balance is CAD {s.current_cash_balance:,.0f} with CAD {s.safe_to_spend:,.0f} "
            f"Safe-to-Spend (above your CAD {forecast.assumptions.minimum_reserve:,.0f} reserve). "
            f"{clarification_q}"
        )
    elif comparison is not None and comparison.applied_scenarios:
        delta_prob = comparison.delta_shortfall_probability * 100
        sign = "+" if delta_prob >= 0 else ""
        answer = (
            f"Compared to your baseline, the simulated scenario changes 6-week shortfall risk by "
            f"{sign}{delta_prob:.1f} percentage points (to {comparison.simulated.summary.overall_shortfall_probability:.1%}) "
            f"and shifts your median minimum cash balance by CAD {comparison.delta_min_balance_p50:+,.0f} "
            f"(to CAD {comparison.simulated.summary.minimum_projected_balance_p50:,.0f}). "
            f"Safe-to-Spend updates to CAD {comparison.simulated.summary.safe_to_spend:,.0f}. "
            f"{comparison.earliest_shortage_change}."
        )
    elif week_match:
        wnum = int(week_match.group(1))
        wk = forecast.weekly_weather[wnum - 1]
        answer = (
            f"Week {wk.week_number} ({wk.start_date} to {wk.end_date}) has a {wk.weather_label} forecast "
            f"with a {wk.shortfall_probability:.1%} probability of dropping below CAD 0 on any day that week "
            f"and a projected closing balance of CAD {wk.projected_closing_balance:,.0f} "
            f"(P10 downside: CAD {wk.closing_p10:,.0f}). "
            f"{wk.primary_risk or 'Committed outflows and collection timing tighten your buffer during this window.'}"
        )
    elif "equipment" in ql and "how much" in ql:
        answer = (
            f"Based on your CAD {forecast.assumptions.minimum_reserve:,.0f} minimum reserve and "
            f"{forecast.assumptions.risk_tolerance} risk tolerance, your estimated Safe-to-Spend capacity is "
            f"CAD {s.safe_to_spend:,.0f}. Spending above that increases your risk of dipping below reserve "
            f"around {s.earliest_shortage_date.isoformat() if s.earliest_shortage_date else 'later in the 6-week window'}."
        )
    elif suggested:
        answer = (
            f"I translated your question into a structured simulation ({suggested[0].label or suggested[0].type}). "
            f"Run or review the simulation impact against your current CAD {s.current_cash_balance:,.0f} balance "
            f"and {s.overall_shortfall_probability:.1%} baseline shortfall probability."
        )
    else:
        answer = (
            f"Your current cash balance is CAD {s.current_cash_balance:,.0f}, with CAD {s.safe_to_spend:,.0f} "
            f"Safe-to-Spend above your CAD {forecast.assumptions.minimum_reserve:,.0f} reserve. "
            f"Over the next 6 weeks, there is a {s.overall_shortfall_probability:.1%} model-estimated chance of "
            f"a negative cash balance (median trough: CAD {s.minimum_projected_balance_p50:,.0f}). "
            f"{s.biggest_risk_summary}"
        )

    return CopilotResponse(
        mode="rule_based_fallback",
        answer=answer,
        key_drivers=drivers,
        recommended_actions=s.recommended_actions,
        suggested_scenarios=suggested,
        needs_clarification=needs_clarification,
        clarification_question=clarification_q,
    )


def _build_gemini_context(
    forecast: ForecastResult,
    comparison: Optional[ScenarioComparisonResult],
) -> dict:
    """Build minimal verified context for Gemini, redacting client names for non-synthetic uploads."""
    redact = not forecast.is_synthetic
    alias_map: dict[str, str] = {}

    def _alias(name: Optional[str]) -> Optional[str]:
        if not name or not redact:
            return name
        if name not in alias_map:
            alias_map[name] = f"Client-{len(alias_map) + 1}"
        return alias_map[name]

    def _scrub_text(text: Optional[str]) -> Optional[str]:
        if not text or not redact:
            return text
        out = text
        for orig, alias in alias_map.items():
            out = out.replace(orig, alias)
        return out

    # Pre-register biggest client and open invoice client names before scrubbing text fields
    biggest_alias = _alias(forecast.biggest_client_name)
    open_invs = []
    for inv in forecast.open_invoices:
        d = inv.model_dump(mode="json")
        d["client_name"] = _alias(inv.client_name)
        open_invs.append(d)

    summary_dump = forecast.summary.model_dump(mode="json")
    summary_dump["biggest_risk_summary"] = _scrub_text(summary_dump.get("biggest_risk_summary"))
    summary_dump["recommended_actions"] = [
        _scrub_text(act) for act in summary_dump.get("recommended_actions", [])
    ]

    weekly_dump = []
    for w in forecast.weekly_weather:
        wd = w.model_dump(mode="json")
        wd["primary_risk"] = _scrub_text(wd.get("primary_risk"))
        weekly_dump.append(wd)

    payload: dict = {
        "business_name": "Uploaded Business Session" if redact else forecast.business_name,
        "currency": forecast.currency,
        "as_of_date": forecast.as_of_date.isoformat(),
        "assumptions": forecast.assumptions.model_dump(mode="json"),
        "summary": summary_dump,
        "weekly_weather": weekly_dump,
        "open_invoices": open_invs,
        "biggest_client_name": biggest_alias,
        "biggest_client_share": forecast.biggest_client_share,
    }
    if comparison is not None:
        sim_summary = comparison.simulated.summary.model_dump(mode="json")
        sim_summary["biggest_risk_summary"] = _scrub_text(sim_summary.get("biggest_risk_summary"))
        sim_summary["recommended_actions"] = [
            _scrub_text(act) for act in sim_summary.get("recommended_actions", [])
        ]
        sim_weekly = []
        for w in comparison.simulated.weekly_weather:
            wd = w.model_dump(mode="json")
            wd["primary_risk"] = _scrub_text(wd.get("primary_risk"))
            sim_weekly.append(wd)

        payload["scenario_comparison"] = {
            "applied_scenarios": [sc.model_dump(mode="json") for sc in comparison.applied_scenarios],
            "delta_shortfall_probability": comparison.delta_shortfall_probability,
            "delta_min_balance_p50": comparison.delta_min_balance_p50,
            "delta_safe_to_spend": comparison.delta_safe_to_spend,
            "delta_closing_balance": comparison.delta_closing_balance,
            "earliest_shortage_change": comparison.earliest_shortage_change,
            "simulated_summary": sim_summary,
            "simulated_weekly_weather": sim_weekly,
        }
    return payload


def generate_copilot_response(
    forecast: ForecastResult,
    comparison: Optional[ScenarioComparisonResult] = None,
    question: Optional[str] = None,
    prior_question: Optional[str] = None,
    pending_clarification: Optional[str] = None,
) -> CopilotResponse:
    """Interpret verified forecast outputs via Gemini structured outputs, with deterministic fallback."""
    effective_question = question
    if prior_question and question:
        effective_question = f"{prior_question.strip()}. Follow-up details: {question.strip()}"

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or not forecast.is_synthetic:
        # Restrict external Gemini calls to synthetic demo data and fallback locally otherwise
        return _rule_based_explanation(forecast, comparison, effective_question)

    try:
        from google import genai

        model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        client = genai.Client(api_key=api_key)

        context_payload = _build_gemini_context(forecast, comparison)

        prompt = (
            "You are CashCast AI Copilot, a helpful fintech assistant for small business owners.\n"
            "STRICT RULES:\n"
            "1. Use ONLY financial numbers present in the verified JSON below. NEVER compute, alter, or invent numbers.\n"
            "2. Never present advice as guaranteed financial advice or claim you can execute transactions.\n"
            "3. If the user asks a What-If question that omits required numeric parameters (such as employee salary, "
            "equipment price, delay days, or % decline), set needs_clarification=true, ask for the missing parameter(s) "
            "in clarification_question, and leave suggested_scenarios empty.\n"
            "4. If all required parameters ARE present in the user question, populate suggested_scenarios.\n\n"
            f"USER QUESTION: {effective_question or 'Summarize my 6-week cash weather forecast, main risks, and top actions.'}\n"
            + (f"PREVIOUS CLARIFICATION ASKED: {pending_clarification}\n" if pending_clarification else "")
            + f"\nVERIFIED FORECAST JSON:\n{json.dumps(context_payload)}"
        )

        # Prefer generate_content with structured output schema for broad model compatibility
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": _GeminiCopilotSchema,
            },
        )
        parsed = _GeminiCopilotSchema.model_validate_json(response.text)

        # Double-check LLM didn't hallucinate missing scenario parameters
        if parsed.suggested_scenarios and effective_question:
            needs_clar, clar_q = _validate_scenario_parameters(parsed.suggested_scenarios, effective_question)
            if needs_clar:
                return CopilotResponse(
                    mode="gemini",
                    answer=parsed.answer,
                    key_drivers=parsed.key_drivers,
                    recommended_actions=parsed.recommended_actions,
                    suggested_scenarios=[],
                    needs_clarification=True,
                    clarification_question=clar_q,
                )

        return CopilotResponse(
            mode="gemini",
            answer=parsed.answer,
            key_drivers=parsed.key_drivers,
            recommended_actions=parsed.recommended_actions,
            suggested_scenarios=parsed.suggested_scenarios,
            needs_clarification=parsed.needs_clarification,
            clarification_question=parsed.clarification_question,
        )
    except Exception:
        # Graceful rule-based fallback on any API key, network, quota, or validation failure
        return _rule_based_explanation(forecast, comparison, effective_question)
