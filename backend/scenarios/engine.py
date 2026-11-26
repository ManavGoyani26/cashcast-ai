from __future__ import annotations

from datetime import timedelta
from typing import Optional

from backend.api.schemas import (
    BusinessDataset,
    ForecastAssumptions,
    RecurringItem,
    ScenarioComparisonResult,
    ScenarioSpec,
)
from backend.forecasting.engine import SimulationModifiers, _identify_biggest_client, run_forecast


def apply_scenarios_and_compare(
    dataset: BusinessDataset,
    scenarios: list[ScenarioSpec],
    assumptions: Optional[ForecastAssumptions] = None,
) -> ScenarioComparisonResult:
    """Run baseline and simulated forecasts using identical RNG seeds without mutating dataset."""
    if assumptions is None:
        assumptions = ForecastAssumptions(
            minimum_reserve=dataset.profile.default_minimum_reserve
        )

    baseline = run_forecast(dataset=dataset, assumptions=assumptions)

    # Clone dataset for scenario transformations so original data is untouched
    sim_dataset = dataset.model_copy(deep=True)
    modifiers = SimulationModifiers()
    as_of = sim_dataset.profile.as_of_date
    horizon = assumptions.horizon_days
    default_start = as_of + timedelta(days=1)
    biggest_client, _ = _identify_biggest_client(sim_dataset)

    open_invoices = [
        inv for inv in sim_dataset.invoices if inv.status != "paid" and inv.paid_date is None
    ]

    for idx, sc in enumerate(scenarios):
        start_dt = sc.start_date or default_start

        if sc.type == "hire_employee":
            amount = sc.amount if sc.amount is not None else 2500.0
            cadence = sc.cadence or "biweekly"
            sim_dataset.recurring_items.append(
                RecurringItem(
                    id=f"SC-HIRE-{idx}",
                    name=sc.label or "New Employee Payroll",
                    direction="outflow",
                    amount=amount,
                    cadence=cadence,
                    next_date=start_dt,
                    category="Payroll",
                    counterparty="New Hire",
                    is_discretionary=False,
                    confidence=1.0,
                )
            )

        elif sc.type == "lose_biggest_client":
            target_client = sc.client_name or biggest_client
            if target_client:
                modifiers.lost_client_name = target_client
                # Note: already-issued collectible open invoices are preserved!
                if (
                    modifiers.lost_client_effective_date is None
                    or start_dt < modifiers.lost_client_effective_date
                ):
                    modifiers.lost_client_effective_date = start_dt

                # Also remove deterministic recurring inflows (confidence == 1.0) for that client >= effective date
                updated_rec = []
                for item in sim_dataset.recurring_items:
                    if item.direction == "inflow" and item.counterparty == target_client:
                        # Only keep if before effective_date; if recurring starts >= effective_date, drop
                        if item.next_date >= start_dt:
                            continue
                    updated_rec.append(item)
                sim_dataset.recurring_items = updated_rec

        elif sc.type == "delay_invoice":
            delay = sc.delay_days if sc.delay_days is not None else 14
            target_inv = _resolve_target_invoice(open_invoices, sc.invoice_id)
            if target_inv is not None:
                modifiers.invoice_day_shifts[target_inv.id] = (
                    modifiers.invoice_day_shifts.get(target_inv.id, 0) + delay
                )

        elif sc.type == "accelerate_invoice":
            days_early = sc.days_earlier if sc.days_earlier is not None else 7
            target_inv = _resolve_target_invoice(open_invoices, sc.invoice_id)
            if target_inv is not None:
                modifiers.invoice_day_shifts[target_inv.id] = (
                    modifiers.invoice_day_shifts.get(target_inv.id, 0) - days_early
                )

        elif sc.type == "purchase_equipment":
            amount = sc.amount if sc.amount is not None else 5000.0
            label = sc.label or "Equipment Purchase"
            modifiers.one_time_events.append((start_dt, -abs(amount), label))

        elif sc.type == "revenue_decline":
            pct = sc.percent_change if sc.percent_change is not None else 20.0
            dur = sc.duration_days if sc.duration_days is not None else horizon
            end_dt = start_dt + timedelta(days=dur - 1)
            mult = max(0.0, 1.0 - (pct / 100.0))
            modifiers.inflow_multipliers.append((start_dt, end_dt, mult))

        elif sc.type == "reduce_discretionary":
            dur = sc.duration_days if sc.duration_days is not None else horizon
            end_dt = start_dt + timedelta(days=dur - 1)
            if sc.percent_change is not None:
                mult = max(0.0, 1.0 - (sc.percent_change / 100.0))
            elif sc.amount is not None:
                # Convert CAD monthly reduction into percentage against discretionary recurring outflows
                disc_monthly = sum(
                    r.amount
                    for r in sim_dataset.recurring_items
                    if r.direction == "outflow" and r.is_discretionary
                )
                if disc_monthly > 0:
                    mult = max(0.0, 1.0 - min(1.0, sc.amount / disc_monthly))
                else:
                    mult = 1.0
            else:
                mult = 0.5
            modifiers.outflow_multipliers["discretionary"] = (start_dt, end_dt, mult)

    simulated = run_forecast(
        dataset=sim_dataset,
        assumptions=assumptions,
        modifiers=modifiers,
    )

    base_close = baseline.daily_forecast[-1].p50 if baseline.daily_forecast else baseline.summary.current_cash_balance
    sim_close = simulated.daily_forecast[-1].p50 if simulated.daily_forecast else simulated.summary.current_cash_balance

    base_short = baseline.summary.earliest_shortage_date
    sim_short = simulated.summary.earliest_shortage_date
    if base_short is None and sim_short is None:
        shortage_change = "No cash shortage projected in either scenario"
    elif base_short is None and sim_short is not None:
        shortage_change = f"Introduces shortage risk starting {sim_short.isoformat()}"
    elif base_short is not None and sim_short is None:
        shortage_change = f"Eliminates projected shortage (previously {base_short.isoformat()})"
    else:
        delta_days = (sim_short - base_short).days  # type: ignore[operator]
        if delta_days < 0:
            shortage_change = f"Shortage arrives {abs(delta_days)} day(s) earlier ({sim_short.isoformat()})"  # type: ignore[union-attr]
        elif delta_days > 0:
            shortage_change = f"Shortage delayed by {delta_days} day(s) ({sim_short.isoformat()})"  # type: ignore[union-attr]
        else:
            shortage_change = f"Earliest shortage date unchanged ({sim_short.isoformat()})"  # type: ignore[union-attr]

    return ScenarioComparisonResult(
        baseline=baseline,
        simulated=simulated,
        applied_scenarios=scenarios,
        delta_shortfall_probability=round(
            simulated.summary.overall_shortfall_probability
            - baseline.summary.overall_shortfall_probability,
            4,
        ),
        delta_min_balance_p50=round(
            simulated.summary.minimum_projected_balance_p50
            - baseline.summary.minimum_projected_balance_p50,
            2,
        ),
        delta_min_balance_p10=round(
            simulated.summary.minimum_projected_balance_p10
            - baseline.summary.minimum_projected_balance_p10,
            2,
        ),
        delta_safe_to_spend=round(
            simulated.summary.safe_to_spend - baseline.summary.safe_to_spend,
            2,
        ),
        delta_closing_balance=round(sim_close - base_close, 2),
        earliest_shortage_change=shortage_change,
    )


def _resolve_target_invoice(open_invoices: list, invoice_id: Optional[str]):
    if not open_invoices:
        return None
    if invoice_id:
        for inv in open_invoices:
            if inv.id == invoice_id:
                return inv
    # Default to largest open invoice
    return max(open_invoices, key=lambda inv: inv.amount)
