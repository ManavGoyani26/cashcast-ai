from __future__ import annotations

from datetime import date, timedelta
from typing import Optional
import numpy as np

from backend.api.schemas import WeatherCondition, WeeklyWeatherCard


def classify_weather(shortfall_probability: float) -> tuple[WeatherCondition, str, str]:
    """Classify weekly cash shortfall probability using documented product assumptions.

    Thresholds:
      - Sunny: < 5%
      - Partly cloudy: 5% to < 15%
      - Cloudy: 15% to < 30%
      - Rainy: 30% to < 50%
      - Stormy: >= 50%
    """
    if shortfall_probability < 0.05:
        return "sunny", "Sunny", "Low Risk"
    if shortfall_probability < 0.15:
        return "partly_cloudy", "Partly Cloudy", "Watchful"
    if shortfall_probability < 0.30:
        return "cloudy", "Cloudy", "Moderate Risk"
    if shortfall_probability < 0.50:
        return "rainy", "Rainy", "High Risk"
    return "stormy", "Stormy", "Critical Risk"


def build_weekly_weather_cards(
    as_of_date: date,
    sim_balances: np.ndarray,
    daily_events: list[list[str]],
    mean_inflows: np.ndarray,
    mean_outflows: np.ndarray,
) -> list[WeeklyWeatherCard]:
    """Build 6 weekly forecast cards from daily Monte Carlo paths (shape: N x 42).

    Weekly shortfall probability is defined as the probability of a negative cash
    balance on ANY day during that 7-day week (not solely the closing balance).
    """
    horizon_days = sim_balances.shape[1]
    num_weeks = min(6, horizon_days // 7)
    cards: list[WeeklyWeatherCard] = []

    for w in range(num_weeks):
        start_idx = w * 7
        end_idx = start_idx + 7
        week_slice = sim_balances[:, start_idx:end_idx]

        # Probability of negative balance on ANY day in the week
        any_negative = np.any(week_slice < 0.0, axis=1)
        shortfall_prob = float(np.mean(any_negative))

        closing_slice = week_slice[:, -1]
        closing_p50 = float(np.percentile(closing_slice, 50))
        closing_p10 = float(np.percentile(closing_slice, 10))
        closing_p90 = float(np.percentile(closing_slice, 90))

        condition, label, badge = classify_weather(shortfall_prob)

        # Determine primary financial risk driver for this week if risk >= 5% or tight cash
        primary_risk = _identify_week_risk(
            shortfall_prob=shortfall_prob,
            closing_p10=closing_p10,
            week_events=daily_events[start_idx:end_idx],
            week_outflows=mean_outflows[start_idx:end_idx],
            week_inflows=mean_inflows[start_idx:end_idx],
        )

        week_start_dt = as_of_date + timedelta(days=start_idx + 1)
        week_end_dt = as_of_date + timedelta(days=end_idx)

        cards.append(
            WeeklyWeatherCard(
                week_number=w + 1,
                start_date=week_start_dt,
                end_date=week_end_dt,
                projected_closing_balance=round(closing_p50, 2),
                closing_p10=round(closing_p10, 2),
                closing_p90=round(closing_p90, 2),
                shortfall_probability=round(shortfall_prob, 4),
                weather_condition=condition,
                weather_label=label,
                risk_badge=badge,
                primary_risk=primary_risk,
            )
        )

    return cards


def _identify_week_risk(
    shortfall_prob: float,
    closing_p10: float,
    week_events: list[list[str]],
    week_outflows: np.ndarray,
    week_inflows: np.ndarray,
) -> Optional[str]:
    flattened_events = [ev for day_evs in week_events for ev in day_evs]
    outflow_events = [ev for ev in flattened_events if "(-" in ev]
    inflow_events = [ev for ev in flattened_events if "(+" in ev]

    if shortfall_prob < 0.05 and closing_p10 >= 0:
        return None

    total_out = float(np.sum(week_outflows))
    total_in = float(np.sum(week_inflows))

    if outflow_events and total_out > total_in:
        # Highlight largest named outflow event(s)
        top_out = outflow_events[0]
        if len(outflow_events) > 1:
            return f"Heavy outflows ({top_out} + {len(outflow_events) - 1} more) outpace collections"
        return f"Committed outflow pressure: {top_out}"

    if inflow_events:
        return f"Dependent on timely collection of {inflow_events[0]}"

    if total_out > total_in:
        return "Operating outflows exceed projected baseline inflows"

    return "Tight cash buffer leaves little room for revenue dips or payment delays"
