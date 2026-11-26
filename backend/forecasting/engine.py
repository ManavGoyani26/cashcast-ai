from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional
import numpy as np
import pandas as pd
from scipy import stats

from backend.api.schemas import (
    BusinessDataset,
    DailyForecastPoint,
    ForecastAssumptions,
    ForecastResult,
    ForecastSummary,
    Invoice,
)
from backend.forecasting.deterministic import (
    compute_current_cash_balance,
    compute_deterministic_daily_flows,
    expand_recurring_dates,
)
from backend.risk.weather import build_weekly_weather_cards


@dataclass
class SimulationModifiers:
    """Non-mutating modifiers injected by the What-If scenario engine."""

    one_time_events: list[tuple[date, float, str]] = field(default_factory=list)
    outflow_multipliers: dict[str, tuple[date, date, float]] = field(default_factory=dict)
    inflow_multipliers: list[tuple[date, date, float]] = field(default_factory=list)
    lost_client_name: Optional[str] = None
    lost_client_effective_date: Optional[date] = None
    invoice_day_shifts: dict[str, int] = field(default_factory=dict)  # invoice_id -> +/- days


def _identify_biggest_client(dataset: BusinessDataset) -> tuple[Optional[str], float]:
    """Identify the largest revenue client and its share of total revenue."""
    totals: dict[str, float] = {}
    for inv in dataset.invoices:
        totals[inv.client_name] = totals.get(inv.client_name, 0.0) + inv.amount

    if not totals:
        for tx in dataset.transactions:
            if tx.amount > 0:
                totals[tx.counterparty] = totals.get(tx.counterparty, 0.0) + tx.amount

    if not totals:
        return None, 0.0

    grand_total = sum(totals.values())
    if grand_total <= 0:
        return None, 0.0

    biggest = max(totals.items(), key=lambda kv: kv[1])
    return biggest[0], round(biggest[1] / grand_total, 4)


def _calibrate_delay_params(
    dataset: BusinessDataset,
) -> tuple[dict[str, np.ndarray], np.ndarray, bool]:
    """Extract empirical invoice payment delays (paid_date - due_date) by client & overall."""
    by_client: dict[str, list[int]] = {}
    overall: list[int] = []

    for inv in dataset.invoices:
        if inv.status == "paid" and inv.paid_date is not None:
            delay = (inv.paid_date - inv.due_date).days
            overall.append(delay)
            by_client.setdefault(inv.client_name, []).append(delay)

    insufficient_history = len(overall) < 3
    if insufficient_history:
        # Prior fallback when fewer than 3 historical paid invoices exist
        overall_arr = np.array([2, 4, 6, 8, 12], dtype=float)
    else:
        overall_arr = np.array(overall, dtype=float)

    client_arrays = {
        k: np.array(v, dtype=float) for k, v in by_client.items() if len(v) >= 3
    }
    return client_arrays, overall_arr, insufficient_history


def _detect_pos_daily_pattern(
    dataset: BusinessDataset,
) -> Optional[dict[int, tuple[float, float]]]:
    """Detect whether the business has frequent daily POS-style sales (>= 20 income txs in 90d).

    When >= 180 days of history are available, adjusts the 90-day weekday baseline by the
    historical seasonal ratio for the upcoming forecast month to avoid summer/winter bias.
    """
    as_of = dataset.profile.as_of_date
    cutoff = as_of - timedelta(days=90)
    all_income = [tx for tx in dataset.transactions if tx.amount > 0 and tx.date <= as_of]
    recent_income = [tx for tx in all_income if tx.date >= cutoff]
    if len(recent_income) < 20:
        return None

    df = pd.DataFrame([{"date": tx.date, "amount": tx.amount} for tx in recent_income])
    df["dow"] = pd.to_datetime(df["date"]).dt.day_of_week
    daily = df.groupby(["date", "dow"], as_index=False)["amount"].sum()

    # Seasonal ratio: compare target forecast month's historical daily average against recent 90d average
    seasonal_ratio = 1.0
    if len(all_income) >= 180:
        df_all = pd.DataFrame([{"date": tx.date, "amount": tx.amount} for tx in all_income])
        df_all_daily = df_all.groupby("date", as_index=False)["amount"].sum()
        df_all_daily["month"] = pd.to_datetime(df_all_daily["date"]).dt.month
        target_month = (as_of + timedelta(days=21)).month
        recent_mean = float(daily["amount"].mean())
        target_sub = df_all_daily[df_all_daily["month"] == target_month]["amount"]
        if len(target_sub) >= 10 and recent_mean > 0:
            seasonal_ratio = float(np.clip(float(target_sub.mean()) / recent_mean, 0.65, 1.45))

    dow_stats: dict[int, tuple[float, float]] = {}
    global_mean = float(daily["amount"].mean()) * seasonal_ratio
    global_std = (
        float(daily["amount"].std(ddof=1)) * seasonal_ratio
        if len(daily) > 1
        else global_mean * 0.2
    )

    for dow in range(7):
        sub = daily[daily["dow"] == dow]["amount"]
        if len(sub) >= 3:
            m = float(sub.mean()) * seasonal_ratio
            s = float(sub.std(ddof=1)) * seasonal_ratio
            dow_stats[dow] = (m, max(s, m * 0.12))
        else:
            dow_stats[dow] = (global_mean, max(global_std, global_mean * 0.15))
    return dow_stats


def _calibrate_unbilled_project_model(
    dataset: BusinessDataset,
    lost_client_name: Optional[str],
    open_invoices: list[Invoice],
) -> tuple[float, float, float, int]:
    """Estimate daily arrival probability, distribution, and start day for new unbilled B2B revenue.

    Requires >= 3 historical income transactions to extrapolate. Excludes counterparties
    covered by explicit RecurringItem inflows to prevent double-counting. For clients with
    current open invoices, delays new unbilled arrivals until after their open cycle + 14d
    (minimum Day 21) so short-cycle clients can still generate late-horizon collections
    without double-counting near-term open invoices.
    """
    as_of = dataset.profile.as_of_date
    cutoff = as_of - timedelta(days=180)
    hist_income = [
        tx
        for tx in dataset.transactions
        if tx.amount > 0
        and cutoff <= tx.date <= as_of
        and (lost_client_name is None or tx.counterparty != lost_client_name)
    ]
    if len(hist_income) < 3:
        return 0.0, 0.0, 0.0, 21

    explicit_counterparties = {
        r.counterparty for r in dataset.recurring_items if r.direction == "inflow"
    }
    # Clients whose open invoice is due late in the horizon (> 14d out) are already represented in Weeks 3-6
    late_open_clients = {
        inv.client_name
        for inv in open_invoices
        if (inv.due_date - as_of).days > 14
    }
    lumpy_txs = [
        tx
        for tx in hist_income
        if tx.counterparty not in explicit_counterparties
        and tx.counterparty not in late_open_clients
    ]
    if len(lumpy_txs) < 3:
        return 0.0, 0.0, 0.0, 21

    span_days = max(60, (as_of - min(tx.date for tx in hist_income)).days)
    arrival_prob_per_day = min(0.25, len(lumpy_txs) / float(span_days))
    amounts = np.array([tx.amount for tx in lumpy_txs], dtype=float)
    mean_amt = float(np.mean(amounts))
    std_amt = float(np.std(amounts, ddof=1)) if len(amounts) > 1 else mean_amt * 0.25

    # Earliest day new short-cycle unbilled revenue can arrive (after near-term open invoice cycles)
    near_due_days = [
        max(0, (inv.due_date - as_of).days)
        for inv in open_invoices
        if inv.client_name not in explicit_counterparties
        and inv.client_name not in late_open_clients
    ]
    start_day_idx = max(21, max(near_due_days) + 14) if near_due_days else 21
    return arrival_prob_per_day, mean_amt, max(std_amt, mean_amt * 0.15), start_day_idx


def _calibrate_variable_expenses(
    dataset: BusinessDataset,
) -> tuple[float, float, float]:
    """Calibrate historical non-recurring operating expenses (e.g. freelance, variable ops).

    Excludes recurring outflows (already in RecurringItem) and one-time equipment outlays,
    and requires >= 3 non-recurring operating expenses in the trailing 180 days.
    """
    as_of = dataset.profile.as_of_date
    cutoff = as_of - timedelta(days=180)
    var_expenses = [
        tx
        for tx in dataset.transactions
        if tx.amount < 0
        and not tx.is_recurring
        and tx.transaction_type != "equipment"
        and cutoff <= tx.date <= as_of
    ]
    if len(var_expenses) < 3:
        return 0.0, 0.0, 0.0

    span_days = max(60, (as_of - min(tx.date for tx in var_expenses)).days)
    arrival_prob_per_day = min(0.30, len(var_expenses) / float(span_days))
    amounts = np.array([abs(tx.amount) for tx in var_expenses], dtype=float)
    mean_amt = float(np.mean(amounts))
    std_amt = float(np.std(amounts, ddof=1)) if len(amounts) > 1 else mean_amt * 0.25
    return arrival_prob_per_day, mean_amt, max(std_amt, mean_amt * 0.15)


def run_forecast(
    dataset: BusinessDataset,
    assumptions: Optional[ForecastAssumptions] = None,
    modifiers: Optional[SimulationModifiers] = None,
) -> ForecastResult:
    """Run deterministic + reproducible Monte Carlo 42-day cash flow forecast."""
    if assumptions is None:
        assumptions = ForecastAssumptions(
            minimum_reserve=dataset.profile.default_minimum_reserve
        )
    if modifiers is None:
        modifiers = SimulationModifiers()

    as_of = dataset.profile.as_of_date
    horizon = assumptions.horizon_days
    n_sims = assumptions.num_simulations
    start_dt = as_of + timedelta(days=1)
    end_dt = as_of + timedelta(days=horizon)

    current_cash = compute_current_cash_balance(dataset)
    biggest_client, biggest_share = _identify_biggest_client(dataset)

    # Apply invoice due-date shifts (delay / accelerate scenarios) onto a working list without mutating original
    working_open_invoices: list[Invoice] = []
    for inv in dataset.invoices:
        if inv.status == "paid" or inv.paid_date is not None:
            continue
        shift = modifiers.invoice_day_shifts.get(inv.id, 0)
        shifted_due = inv.due_date + timedelta(days=shift)
        working_open_invoices.append(
            inv.model_copy(update={"due_date": shifted_due})
        )

    # Build a temporary dataset view for deterministic flows with shifted invoices
    det_dataset = dataset.model_copy(
        update={
            "invoices": [
                inv for inv in dataset.invoices if inv.status == "paid" or inv.paid_date is not None
            ]
            + working_open_invoices
        }
    )

    det_inflows, det_outflows, events = compute_deterministic_daily_flows(
        dataset=det_dataset,
        horizon_days=horizon,
        one_time_events=modifiers.one_time_events,
        outflow_multipliers=modifiers.outflow_multipliers,
        inflow_multipliers=modifiers.inflow_multipliers,
    )

    # Compute deterministic baseline daily balances
    det_balances = np.zeros(horizon, dtype=float)
    running = current_cash
    for d in range(horizon):
        running = running + det_inflows[d] - det_outflows[d]
        det_balances[d] = running

    # Separate deterministic inflows WITHOUT open invoices so Monte Carlo doesn't double-count them
    det_non_invoice_inflows = np.array(det_inflows, dtype=float)
    for inv in working_open_invoices:
        expected_dt = max(start_dt, inv.due_date)
        if start_dt <= expected_dt <= end_dt:
            idx = (expected_dt - start_dt).days
            det_non_invoice_inflows[idx] -= inv.amount
    det_non_invoice_inflows = np.maximum(0.0, det_non_invoice_inflows)

    det_outflows_arr = np.array(det_outflows, dtype=float)

    # Initialize isolated, reproducible RNG child streams via SeedSequence
    seed_seq = np.random.SeedSequence(assumptions.seed)
    child_seeds = seed_seq.spawn(4)
    rng_inv = np.random.default_rng(child_seeds[0])
    rng_rec = np.random.default_rng(child_seeds[1])
    rng_rev = np.random.default_rng(child_seeds[2])
    rng_exp = np.random.default_rng(child_seeds[3])
    sim_inflows = np.tile(det_non_invoice_inflows, (n_sims, 1))
    sim_outflows = np.tile(det_outflows_arr, (n_sims, 1))

    # Calibrate historical behaviour
    client_delays, overall_delays, insufficient_inv_hist = _calibrate_delay_params(dataset)
    pos_pattern = _detect_pos_daily_pattern(dataset)
    insufficient_tx_hist = len([tx for tx in dataset.transactions if tx.date <= as_of]) < 10

    # A. Stochastic Open Invoices (each open invoice collected at most once per simulation)
    for inv in working_open_invoices:
        delay_pool = client_delays.get(inv.client_name, overall_delays)
        std_d = float(np.std(delay_pool, ddof=1)) if len(delay_pool) > 1 else 4.0
        std_d = max(std_d, 2.5)

        # Sample empirical bootstrap + small Gaussian jitter via scipy.stats.norm
        sampled_base = rng_inv.choice(delay_pool, size=n_sims, replace=True)
        jitter = stats.norm.rvs(loc=0.0, scale=std_d * 0.35, size=n_sims, random_state=rng_inv)
        total_delays = np.round(sampled_base + jitter).astype(int)

        # If invoice was explicitly accelerated, cap extra positive delay slightly
        shift = modifiers.invoice_day_shifts.get(inv.id, 0)
        if shift < 0:
            total_delays = np.minimum(total_delays, 2)

        # Small risk (3% for overdue, 1.5% for open) that collection slips past horizon
        non_collect_prob = 0.03 if inv.status == "overdue" else 0.015
        collected_mask = rng_inv.random(n_sims) >= non_collect_prob

        for s in range(n_sims):
            if not collected_mask[s]:
                continue
            raw_pay_dt = inv.due_date + timedelta(days=int(total_delays[s]))
            # Already-open invoice cannot be collected before tomorrow (day 1)
            pay_dt = max(start_dt, raw_pay_dt)
            idx = (pay_dt - start_dt).days
            if 0 <= idx < horizon:
                amt = inv.amount
                for s_d, e_d, mult in modifiers.inflow_multipliers:
                    if s_d <= pay_dt <= e_d:
                        amt *= mult
                sim_inflows[s, idx] += amt

    # B. Uncertain Recurring Items (confidence < 1.0)
    for item in dataset.recurring_items:
        if item.confidence >= 1.0:
            continue
        # If lost client scenario is active, skip future unbilled inflows from that client after effective date
        occ_dates = expand_recurring_dates(item, start_dt, end_dt)
        for dt in occ_dates:
            if (
                item.direction == "inflow"
                and modifiers.lost_client_name
                and item.counterparty == modifiers.lost_client_name
                and modifiers.lost_client_effective_date is not None
                and dt >= modifiers.lost_client_effective_date
            ):
                continue

            idx = (dt - start_dt).days
            if not (0 <= idx < horizon):
                continue

            if item.direction == "inflow":
                arrives = rng_rec.random(n_sims) < item.confidence
                # Payment delay of 0..8 days
                delay_days = rng_rec.integers(0, 9, size=n_sims)
                # Amount variability +/- 15%
                amt_scale = np.clip(
                    stats.norm.rvs(loc=1.0, scale=0.12, size=n_sims, random_state=rng_rec),
                    0.6,
                    1.35,
                )
                for s in range(n_sims):
                    if not arrives[s]:
                        continue
                    target_idx = idx + int(delay_days[s])
                    if 0 <= target_idx < horizon:
                        target_dt = start_dt + timedelta(days=target_idx)
                        amt = item.amount * float(amt_scale[s])
                        for s_d, e_d, mult in modifiers.inflow_multipliers:
                            if s_d <= target_dt <= e_d:
                                amt *= mult
                        sim_inflows[s, target_idx] += amt
            else:
                # Uncertain recurring outflow (e.g., variable weekly supplier cost)
                amt_scale = np.clip(
                    stats.norm.rvs(loc=1.0, scale=0.12, size=n_sims, random_state=rng_rec),
                    0.7,
                    1.4,
                )
                for s in range(n_sims):
                    amt = item.amount * float(amt_scale[s])
                    if item.is_discretionary and "discretionary" in modifiers.outflow_multipliers:
                        s_d, e_d, mult = modifiers.outflow_multipliers["discretionary"]
                        if s_d <= dt <= e_d:
                            amt *= mult
                    sim_outflows[s, idx] += amt

    # C. Unbilled Irregular / Daily Revenue (POS daily sales OR post-open-cycle new projects)
    has_any_income = any(tx.amount > 0 for tx in dataset.transactions if tx.date <= as_of)
    if has_any_income:
        if pos_pattern is not None:
            # Daily POS revenue model by day-of-week
            for d in range(horizon):
                cur_dt = start_dt + timedelta(days=d)
                mean_d, std_d = pos_pattern[cur_dt.weekday()]
                # Apply revenue decline or lost client share if applicable
                mult = 1.0
                for s_d, e_d, m in modifiers.inflow_multipliers:
                    if s_d <= cur_dt <= e_d:
                        mult *= m
                if (
                    modifiers.lost_client_name
                    and modifiers.lost_client_effective_date is not None
                    and cur_dt >= modifiers.lost_client_effective_date
                    and biggest_client == modifiers.lost_client_name
                ):
                    mult *= max(0.0, 1.0 - biggest_share)

                # Truncated normal >= 0 using scipy.stats.truncnorm
                a_clip = (0.0 - mean_d) / std_d
                samples = stats.truncnorm.rvs(
                    a_clip, 6.0, loc=mean_d, scale=std_d, size=n_sims, random_state=rng_rev
                )
                sim_inflows[:, d] += samples * mult
        else:
            # Lumpy B2B business: model short-cycle unbilled inflows after open invoice cycles
            arr_prob, mean_amt, std_amt, start_day_idx = _calibrate_unbilled_project_model(
                dataset,
                lost_client_name=modifiers.lost_client_name,
                open_invoices=working_open_invoices,
            )
            if arr_prob > 0 and mean_amt > 0 and start_day_idx < horizon:
                for d in range(start_day_idx, horizon):
                    cur_dt = start_dt + timedelta(days=d)
                    mult = 1.0
                    for s_d, e_d, m in modifiers.inflow_multipliers:
                        if s_d <= cur_dt <= e_d:
                            mult *= m
                    arrives = rng_rev.random(n_sims) < arr_prob
                    if not np.any(arrives):
                        continue
                    a_clip = (0.0 - mean_amt) / std_amt
                    vals = stats.truncnorm.rvs(
                        a_clip, 5.0, loc=mean_amt, scale=std_amt, size=n_sims, random_state=rng_rev
                    )
                    sim_inflows[:, d] += np.where(arrives, vals * mult, 0.0)

    # D. Stochastic Variable Operating Expenses (calibrated from non-recurring historical op-ex)
    exp_prob, exp_mean, exp_std = _calibrate_variable_expenses(dataset)
    if exp_prob > 0 and exp_mean > 0:
        for d in range(horizon):
            arrives = rng_exp.random(n_sims) < exp_prob
            if not np.any(arrives):
                continue
            a_clip = (0.0 - exp_mean) / exp_std
            vals = stats.truncnorm.rvs(
                a_clip, 5.0, loc=exp_mean, scale=exp_std, size=n_sims, random_state=rng_exp
            )
            sim_outflows[:, d] += np.where(arrives, vals, 0.0)

    # Compute simulated daily cash balance trajectories
    net_daily = sim_inflows - sim_outflows
    sim_balances = current_cash + np.cumsum(net_daily, axis=1)

    p10_arr = np.percentile(sim_balances, 10, axis=0)
    p50_arr = np.percentile(sim_balances, 50, axis=0)
    p90_arr = np.percentile(sim_balances, 90, axis=0)
    shortfall_daily = np.mean(sim_balances < 0.0, axis=0)
    mean_inflows_daily = np.mean(sim_inflows, axis=0)
    mean_outflows_daily = np.mean(sim_outflows, axis=0)

    daily_points: list[DailyForecastPoint] = []
    for d in range(horizon):
        cur_dt = start_dt + timedelta(days=d)
        daily_points.append(
            DailyForecastPoint(
                day_index=d + 1,
                date=cur_dt,
                deterministic_balance=round(float(det_balances[d]), 2),
                p10=round(float(p10_arr[d]), 2),
                p50=round(float(p50_arr[d]), 2),
                p90=round(float(p90_arr[d]), 2),
                shortfall_probability=round(float(shortfall_daily[d]), 4),
                mean_inflow=round(float(mean_inflows_daily[d]), 2),
                mean_outflow=round(float(mean_outflows_daily[d]), 2),
                key_events=events[d],
            )
        )

    weekly_weather = build_weekly_weather_cards(
        as_of_date=as_of,
        sim_balances=sim_balances,
        daily_events=events,
        mean_inflows=mean_inflows_daily,
        mean_outflows=mean_outflows_daily,
    )

    overall_shortfall = float(np.mean(np.any(sim_balances < 0.0, axis=1)))
    min_p50 = float(np.min(p50_arr))
    min_p10 = float(np.min(p10_arr))

    # Earliest shortage date: first day with >= 5% shortfall probability (or >0% if max < 5%)
    earliest_shortage_dt: Optional[date] = None
    earliest_p50_dt: Optional[date] = None
    for d in range(horizon):
        if earliest_shortage_dt is None and shortfall_daily[d] >= 0.05:
            earliest_shortage_dt = start_dt + timedelta(days=d)
        if earliest_p50_dt is None and p50_arr[d] < 0.0:
            earliest_p50_dt = start_dt + timedelta(days=d)
    if earliest_shortage_dt is None:
        for d in range(horizon):
            if shortfall_daily[d] > 0.0:
                earliest_shortage_dt = start_dt + timedelta(days=d)
                break

    # Safe-to-Spend calculation based on risk_tolerance quantile of each sim's 42-day min balance
    sim_mins = np.min(sim_balances, axis=1)
    tol_percentile = {"conservative": 10, "balanced": 25, "aggressive": 50}[
        assumptions.risk_tolerance
    ]
    buffer_floor = float(np.percentile(sim_mins, tol_percentile))
    safe_to_spend = max(
        0.0, round(min(current_cash, buffer_floor) - assumptions.minimum_reserve, 2)
    )

    biggest_risk_summary, recommended_actions = _build_deterministic_insights(
        current_cash=current_cash,
        safe_to_spend=safe_to_spend,
        overall_shortfall=overall_shortfall,
        earliest_shortage_dt=earliest_shortage_dt,
        min_p50=min_p50,
        min_p10=min_p10,
        weekly_weather=weekly_weather,
        open_invoices=working_open_invoices,
        biggest_client=biggest_client,
        biggest_share=biggest_share,
        assumptions=assumptions,
    )

    notes = [
        f"Monte Carlo ({n_sims:,} runs, seed={assumptions.seed}) models payment delays and revenue variability.",
        "Weather thresholds (<5%, 5-15%, 15-30%, 30-50%, >=50%) are product risk assumptions conditional on this model.",
    ]
    if insufficient_inv_hist or insufficient_tx_hist:
        notes.append(
            "Limited historical data detected (<10 transactions or <3 paid invoices); default prior delay distributions applied."
        )

    summary = ForecastSummary(
        current_cash_balance=current_cash,
        safe_to_spend=safe_to_spend,
        minimum_projected_balance_p50=round(min_p50, 2),
        minimum_projected_balance_p10=round(min_p10, 2),
        overall_shortfall_probability=round(overall_shortfall, 4),
        earliest_shortage_date=earliest_shortage_dt,
        earliest_shortage_p50_date=earliest_p50_dt,
        biggest_risk_summary=biggest_risk_summary,
        recommended_actions=recommended_actions,
        model_assumptions_note=" ".join(notes),
    )

    return ForecastResult(
        business_id=dataset.profile.id,
        business_name=dataset.profile.name,
        currency=dataset.profile.currency,
        as_of_date=as_of,
        is_synthetic=dataset.profile.is_synthetic,
        data_source_label=dataset.profile.data_source_label,
        assumptions=assumptions,
        summary=summary,
        weekly_weather=weekly_weather,
        daily_forecast=daily_points,
        open_invoices=working_open_invoices,
        biggest_client_name=biggest_client,
        biggest_client_share=biggest_share,
    )


def _build_deterministic_insights(
    current_cash: float,
    safe_to_spend: float,
    overall_shortfall: float,
    earliest_shortage_dt: Optional[date],
    min_p50: float,
    min_p10: float,
    weekly_weather: list,
    open_invoices: list[Invoice],
    biggest_client: Optional[str],
    biggest_share: float,
    assumptions: ForecastAssumptions,
) -> tuple[str, list[str]]:
    riskiest_week = max(weekly_weather, key=lambda w: w.shortfall_probability)
    actions: list[str] = []

    if overall_shortfall < 0.05:
        risk_summary = (
            f"Low 6-week cash shortfall risk ({overall_shortfall:.1%}). "
            f"Projected median minimum balance stays at CAD {min_p50:,.0f} "
            f"(downside P10: CAD {min_p10:,.0f})."
        )
    else:
        date_str = earliest_shortage_dt.isoformat() if earliest_shortage_dt else "within 6 weeks"
        driver = riskiest_week.primary_risk or "timing mismatch between outflows and inflows"
        risk_summary = (
            f"Week {riskiest_week.week_number} ({riskiest_week.weather_label}, "
            f"{riskiest_week.shortfall_probability:.1%} shortfall risk) is your tightest period. "
            f"Potential shortage begins around {date_str}: {driver}."
        )

    overdue = [inv for inv in open_invoices if inv.status == "overdue"]
    if overdue:
        amt = sum(i.amount for i in overdue)
        actions.append(
            f"Follow up immediately on {len(overdue)} overdue invoice(s) totaling CAD {amt:,.0f} "
            f"(e.g., {overdue[0].client_name})."
        )

    if open_invoices:
        largest = max(open_invoices, key=lambda i: i.amount)
        actions.append(
            f"Offer an early-payment incentive or milestone confirmation on {largest.client_name} "
            f"(CAD {largest.amount:,.0f}, due {largest.due_date.isoformat()})."
        )

    if safe_to_spend <= 0:
        actions.append(
            f"Pause discretionary spending until cash recovers above your CAD {assumptions.minimum_reserve:,.0f} reserve."
        )
    else:
        actions.append(
            f"Keep new discretionary commitments within your CAD {safe_to_spend:,.0f} Safe-to-Spend buffer."
        )

    if biggest_client and biggest_share >= 0.40:
        actions.append(
            f"Diversify pipeline: {biggest_client} represents {biggest_share:.0%} of tracked revenue."
        )

    return risk_summary, actions[:3]
