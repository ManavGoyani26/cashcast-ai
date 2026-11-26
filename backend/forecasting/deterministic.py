from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Optional

from backend.api.schemas import BusinessDataset, RecurringItem


def compute_current_cash_balance(dataset: BusinessDataset) -> float:
    """Compute exact current cash balance from opening balance + historical transactions <= as_of_date."""
    as_of = dataset.profile.as_of_date
    hist_sum = sum(tx.amount for tx in dataset.transactions if tx.date <= as_of)
    return round(dataset.profile.opening_cash_balance + hist_sum, 2)


def add_months(d: date, months: int) -> date:
    month_idx = d.month - 1 + months
    year = d.year + month_idx // 12
    month = month_idx % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def expand_recurring_dates(
    item: RecurringItem,
    start_date: date,
    end_date: date,
    max_end_date: Optional[date] = None,
) -> list[date]:
    """Generate scheduled occurrence dates for a RecurringItem inside [start_date, end_date]."""
    effective_end = min(end_date, max_end_date) if max_end_date else end_date
    if item.next_date > effective_end:
        return []

    dates: list[date] = []
    cur = item.next_date
    step_count = 0
    while cur <= effective_end and step_count < 400:
        if cur >= start_date:
            dates.append(cur)
        if item.cadence == "daily":
            cur = cur + timedelta(days=1)
        elif item.cadence == "weekly":
            cur = cur + timedelta(days=7)
        elif item.cadence == "biweekly":
            cur = cur + timedelta(days=14)
        elif item.cadence == "monthly":
            cur = add_months(item.next_date, step_count + 1)
        elif item.cadence == "quarterly":
            cur = add_months(item.next_date, (step_count + 1) * 3)
        else:
            break
        step_count += 1
    return dates


def compute_deterministic_daily_flows(
    dataset: BusinessDataset,
    horizon_days: int = 42,
    one_time_events: Optional[list[tuple[date, float, str]]] = None,
    outflow_multipliers: Optional[dict[str, tuple[date, date, float]]] = None,
    inflow_multipliers: Optional[list[tuple[date, date, float]]] = None,
) -> tuple[list[float], list[float], list[list[str]]]:
    """Compute deterministic daily inflows, outflows, and labeled events for days 1..horizon_days.

    Only known commitments (confidence == 1.0 recurring outflows/inflows, scheduled one-time items,
    and open invoices placed on max(as_of + 1, due_date)) are included in the deterministic ledger.
    """
    as_of = dataset.profile.as_of_date
    start_dt = as_of + timedelta(days=1)
    end_dt = as_of + timedelta(days=horizon_days)

    det_inflows = [0.0] * horizon_days
    det_outflows = [0.0] * horizon_days
    events: list[list[str]] = [[] for _ in range(horizon_days)]

    def day_idx(dt: date) -> int:
        return (dt - start_dt).days

    # 1. Deterministic recurring commitments (confidence == 1.0)
    for item in dataset.recurring_items:
        if item.confidence < 1.0:
            continue
        occ_dates = expand_recurring_dates(item, start_dt, end_dt)
        for dt in occ_dates:
            idx = day_idx(dt)
            if 0 <= idx < horizon_days:
                amt = item.amount
                if item.direction == "outflow":
                    if item.is_discretionary and outflow_multipliers and "discretionary" in outflow_multipliers:
                        s_d, e_d, mult = outflow_multipliers["discretionary"]
                        if s_d <= dt <= e_d:
                            amt = round(amt * mult, 2)
                    det_outflows[idx] += amt
                    events[idx].append(f"{item.name} (-${amt:,.0f})")
                else:
                    if inflow_multipliers:
                        for s_d, e_d, mult in inflow_multipliers:
                            if s_d <= dt <= e_d:
                                amt = round(amt * mult, 2)
                    det_inflows[idx] += amt
                    events[idx].append(f"{item.name} (+${amt:,.0f})")

    # 2. One-time scenario events (e.g. equipment purchase)
    if one_time_events:
        for dt, signed_amt, label in one_time_events:
            if start_dt <= dt <= end_dt:
                idx = day_idx(dt)
                if signed_amt >= 0:
                    det_inflows[idx] += signed_amt
                    events[idx].append(f"{label} (+${signed_amt:,.0f})")
                else:
                    det_outflows[idx] += abs(signed_amt)
                    events[idx].append(f"{label} (-${abs(signed_amt):,.0f})")

    # 3. Known open / overdue collectible invoices at contractual due date (deterministic baseline)
    for inv in dataset.invoices:
        if inv.status == "paid" or inv.paid_date is not None:
            continue
        expected_dt = max(start_dt, inv.due_date)
        if start_dt <= expected_dt <= end_dt:
            idx = day_idx(expected_dt)
            det_inflows[idx] += inv.amount
            status_tag = "Overdue Invoice" if inv.due_date <= as_of else "Invoice Due"
            events[idx].append(f"{status_tag}: {inv.client_name} (+${inv.amount:,.0f})")

    return det_inflows, det_outflows, events
