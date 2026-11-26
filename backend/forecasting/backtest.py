from __future__ import annotations

from datetime import timedelta
import numpy as np

from backend.api.schemas import BusinessDataset, ForecastAssumptions
from backend.forecasting.engine import run_forecast


def backtest_holdout(
    dataset: BusinessDataset,
    holdout_days: int = 42,
    num_simulations: int = 1000,
) -> dict[str, float | str]:
    """Backtest CashCast Monte Carlo P50 vs. a naive historical-average baseline on the last 42 days.

    Constructs a strict point-in-time snapshot at `cutoff = as_of_date - holdout_days`:
    - Only transactions <= cutoff are visible.
    - Only invoices issued <= cutoff are visible (invoices paid after cutoff appear as open).
    - Actual daily balances over (cutoff, as_of_date] are computed from real transactions.
    """
    as_of = dataset.profile.as_of_date
    cutoff = as_of - timedelta(days=holdout_days)

    hist_txs = [tx for tx in dataset.transactions if tx.date <= cutoff]
    holdout_txs = [tx for tx in dataset.transactions if cutoff < tx.date <= as_of]

    # Build point-in-time invoices as of cutoff
    pit_invoices = []
    for inv in dataset.invoices:
        if inv.issue_date > cutoff:
            continue
        if inv.paid_date is not None and inv.paid_date <= cutoff:
            pit_invoices.append(inv)
        else:
            status = "overdue" if inv.due_date <= cutoff else "open"
            pit_invoices.append(
                inv.model_copy(update={"status": status, "paid_date": None})
            )

    # Shift recurring items' next_date backward/forward to start right after cutoff
    pit_recurring = []
    for item in dataset.recurring_items:
        # Step backward from item.next_date until first occurrence > cutoff
        cur = item.next_date
        step_days = {"daily": 1, "weekly": 7, "biweekly": 14, "monthly": 30, "quarterly": 91}[
            item.cadence
        ]
        while cur - timedelta(days=step_days) > cutoff:
            cur = cur - timedelta(days=step_days)
        pit_recurring.append(item.model_copy(update={"next_date": cur}))

    pit_profile = dataset.profile.model_copy(update={"as_of_date": cutoff})
    pit_dataset = BusinessDataset(
        profile=pit_profile,
        transactions=hist_txs,
        invoices=pit_invoices,
        recurring_items=pit_recurring,
    )

    assumptions = ForecastAssumptions(
        horizon_days=holdout_days,
        num_simulations=num_simulations,
        minimum_reserve=dataset.profile.default_minimum_reserve,
        seed=42,
    )
    forecast = run_forecast(pit_dataset, assumptions=assumptions)

    # Actual daily closing balances during holdout
    start_cash = forecast.summary.current_cash_balance
    actual_daily = np.zeros(holdout_days, dtype=float)
    running = start_cash
    tx_by_day: dict[int, float] = {}
    for tx in holdout_txs:
        d_idx = (tx.date - (cutoff + timedelta(days=1))).days
        if 0 <= d_idx < holdout_days:
            tx_by_day[d_idx] = tx_by_day.get(d_idx, 0.0) + tx.amount
    for d in range(holdout_days):
        running += tx_by_day.get(d, 0.0)
        actual_daily[d] = running

    # Naive baseline: constant daily net drift = historical net / historical span
    if hist_txs:
        hist_span = max(1, (cutoff - min(t.date for t in hist_txs)).days + 1)
        avg_daily_net = sum(t.amount for t in hist_txs) / hist_span
    else:
        avg_daily_net = 0.0
    naive_daily = np.array([start_cash + avg_daily_net * (d + 1) for d in range(holdout_days)])

    p50_daily = np.array([pt.p50 for pt in forecast.daily_forecast])
    p10_daily = np.array([pt.p10 for pt in forecast.daily_forecast])
    p90_daily = np.array([pt.p90 for pt in forecast.daily_forecast])

    mc_mae = float(np.mean(np.abs(p50_daily - actual_daily)))
    naive_mae = float(np.mean(np.abs(naive_daily - actual_daily)))
    mc_rmse = float(np.sqrt(np.mean((p50_daily - actual_daily) ** 2)))
    naive_rmse = float(np.sqrt(np.mean((naive_daily - actual_daily) ** 2)))
    coverage_80 = float(np.mean((actual_daily >= p10_daily) & (actual_daily <= p90_daily)))

    return {
        "business_id": dataset.profile.id,
        "business_name": dataset.profile.name,
        "holdout_days": float(holdout_days),
        "mc_p50_mae_cad": round(mc_mae, 2),
        "naive_mae_cad": round(naive_mae, 2),
        "mc_p50_rmse_cad": round(mc_rmse, 2),
        "naive_rmse_cad": round(naive_rmse, 2),
        "p10_p90_coverage_pct": round(coverage_80 * 100.0, 1),
    }
