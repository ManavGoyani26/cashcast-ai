from __future__ import annotations

from datetime import date, timedelta
import pytest

from backend.api.schemas import (
    BusinessDataset,
    BusinessProfile,
    ForecastAssumptions,
    Invoice,
    RecurringItem,
    ScenarioSpec,
    Transaction,
)
from backend.forecasting.deterministic import compute_current_cash_balance
from backend.forecasting.engine import run_forecast
from backend.forecasting.synthetic_data import generate_all_synthetic_businesses
from backend.risk.weather import classify_weather
from backend.scenarios.engine import apply_scenarios_and_compare


def _make_simple_dataset(
    opening_cash: float = 10000.0,
    transactions: list[Transaction] | None = None,
    invoices: list[Invoice] | None = None,
    recurring_items: list[RecurringItem] | None = None,
) -> BusinessDataset:
    as_of = date(2026, 11, 25)
    return BusinessDataset(
        profile=BusinessProfile(
            id="test-biz",
            name="Test Biz CAD",
            industry="Testing",
            description="Test business",
            currency="CAD",
            as_of_date=as_of,
            opening_cash_balance=opening_cash,
            default_minimum_reserve=2000.0,
            is_synthetic=True,
        ),
        transactions=transactions or [],
        invoices=invoices or [],
        recurring_items=recurring_items or [],
    )


def test_opening_and_closing_balance_calculations():
    as_of = date(2026, 11, 25)
    ds = _make_simple_dataset(
        opening_cash=10000.0,
        transactions=[
            Transaction(
                id="t1",
                date=as_of - timedelta(days=5),
                description="Client payment",
                amount=4000.0,
                category="Income",
                counterparty="Client A",
                transaction_type="income",
            ),
            Transaction(
                id="t2",
                date=as_of - timedelta(days=2),
                description="Rent",
                amount=-1500.0,
                category="Rent",
                counterparty="Landlord",
                transaction_type="rent",
            ),
            # Future transaction (> as_of) must not affect current cash balance
            Transaction(
                id="t3",
                date=as_of + timedelta(days=2),
                description="Future",
                amount=9999.0,
                category="Income",
                counterparty="Client A",
                transaction_type="income",
            ),
        ],
        recurring_items=[
            RecurringItem(
                id="r1",
                name="Fixed Rent",
                direction="outflow",
                amount=1500.0,
                cadence="monthly",
                next_date=as_of + timedelta(days=6),
                category="Rent",
                counterparty="Landlord",
                confidence=1.0,
            )
        ],
    )
    assert compute_current_cash_balance(ds) == 12500.0

    res = run_forecast(ds, ForecastAssumptions(seed=42, num_simulations=1000, minimum_reserve=2000.0))
    assert res.summary.current_cash_balance == 12500.0
    # Rent hits once in 42 days (day 6 and day 36 -> 2 monthly occurrences: Dec 1 and Jan 1)
    # Wait: Nov 25 + 6 = Dec 1, +1 month = Jan 1 <= Nov 25 + 42 (Jan 6)
    expected_close = 12500.0 - 3000.0
    assert res.daily_forecast[-1].deterministic_balance == pytest.approx(expected_close, abs=1e-2)
    assert res.daily_forecast[-1].p50 == pytest.approx(expected_close, abs=1e-2)


def test_zero_income_scenario():
    as_of = date(2026, 11, 25)
    ds = _make_simple_dataset(
        opening_cash=6000.0,
        transactions=[
            Transaction(
                id="t1",
                date=as_of - timedelta(days=10),
                description="Supplies",
                amount=-1000.0,
                category="Supplies",
                counterparty="Vendor",
                transaction_type="supplier",
            )
        ],
        recurring_items=[
            RecurringItem(
                id="r1",
                name="Biweekly Payroll",
                direction="outflow",
                amount=3000.0,
                cadence="biweekly",
                next_date=as_of + timedelta(days=5),
                category="Payroll",
                counterparty="Payroll",
                confidence=1.0,
            )
        ],
    )
    res = run_forecast(ds, ForecastAssumptions(seed=7, num_simulations=1000, minimum_reserve=1000.0))
    assert res.summary.current_cash_balance == 5000.0
    assert all(pt.mean_inflow == 0.0 for pt in res.daily_forecast)
    # Payroll hits on day 5 (5000 -> 2000), day 19 (2000 -> -1000), day 33 (-1000 -> -4000)
    assert res.daily_forecast[-1].p50 == pytest.approx(-4000.0, abs=1e-2)
    assert res.summary.overall_shortfall_probability == 1.0
    assert res.summary.safe_to_spend == 0.0
    assert res.summary.earliest_shortage_date == as_of + timedelta(days=19)


def test_negative_cash_balances_and_weather_classification():
    assert classify_weather(0.02)[0] == "sunny"
    assert classify_weather(0.05)[0] == "partly_cloudy"
    assert classify_weather(0.15)[0] == "cloudy"
    assert classify_weather(0.30)[0] == "rainy"
    assert classify_weather(0.50)[0] == "stormy"

    as_of = date(2026, 11, 25)
    ds = _make_simple_dataset(
        opening_cash=1000.0,
        recurring_items=[
            RecurringItem(
                id="r1",
                name="Rent",
                direction="outflow",
                amount=2500.0,
                cadence="monthly",
                next_date=as_of + timedelta(days=3),
                category="Rent",
                counterparty="Landlord",
                confidence=1.0,
            )
        ],
    )
    res = run_forecast(ds, ForecastAssumptions(seed=42, num_simulations=1000))
    assert res.weekly_weather[0].weather_condition == "stormy"
    assert res.weekly_weather[0].shortfall_probability == 1.0
    # Monthly rent on Nov 28 (-2500) and Dec 28 (-2500) within 42-day window (Nov 26..Jan 6)
    assert res.summary.minimum_projected_balance_p50 == -4000.0


def test_delayed_invoice_without_double_counting():
    as_of = date(2026, 11, 25)
    ds = _make_simple_dataset(
        opening_cash=5000.0,
        invoices=[
            Invoice(
                id="INV-1",
                client_name="Client A",
                issue_date=as_of - timedelta(days=15),
                due_date=as_of + timedelta(days=5),
                amount=10000.0,
                status="open",
                paid_date=None,
                payment_terms_days=20,
                is_biggest_client=True,
            )
        ],
    )
    assumptions = ForecastAssumptions(seed=42, num_simulations=1000, minimum_reserve=1000.0)
    comp = apply_scenarios_and_compare(
        ds,
        scenarios=[ScenarioSpec(type="delay_invoice", invoice_id="INV-1", delay_days=20)],
        assumptions=assumptions,
    )
    # Total mean inflow across 42 days should be <= 10,000 (counted once, never 20,000!)
    total_base_inflow = sum(pt.mean_inflow for pt in comp.baseline.daily_forecast)
    total_sim_inflow = sum(pt.mean_inflow for pt in comp.simulated.daily_forecast)
    assert total_base_inflow <= 10000.01
    assert total_sim_inflow <= 10000.01
    # In baseline, deterministic due date is day 5; in simulated, day 25
    assert comp.baseline.daily_forecast[10].deterministic_balance == pytest.approx(15000.0, abs=1e-2)
    assert comp.simulated.daily_forecast[10].deterministic_balance == pytest.approx(5000.0, abs=1e-2)
    assert comp.simulated.daily_forecast[30].deterministic_balance == pytest.approx(15000.0, abs=1e-2)


def test_client_loss_preserves_collectible_invoices():
    datasets = generate_all_synthetic_businesses()
    agency = datasets["agency"]
    assumptions = ForecastAssumptions(seed=42, num_simulations=1000, minimum_reserve=8000.0)
    comp = apply_scenarios_and_compare(
        agency,
        scenarios=[ScenarioSpec(type="lose_biggest_client", start_date=agency.profile.as_of_date + timedelta(days=1))],
        assumptions=assumptions,
    )
    # Existing open invoices from MapleLeaf Retail Group must STILL be in open_invoices!
    maple_open = [i for i in comp.simulated.open_invoices if i.client_name == "MapleLeaf Retail Group"]
    assert len(maple_open) == 1
    assert maple_open[0].amount == 18500.0
    # Future unbilled MapleLeaf retainer (Dec 28) & new projects should be removed, lowering closing P50
    assert comp.delta_closing_balance < 0
    # Original dataset must remain untouched
    assert any(r.counterparty == "MapleLeaf Retail Group" for r in agency.recurring_items)


def test_hiring_expense_starts_on_specified_date():
    as_of = date(2026, 11, 25)
    ds = _make_simple_dataset(opening_cash=20000.0)
    hire_date = as_of + timedelta(days=15)  # Dec 10
    assumptions = ForecastAssumptions(seed=42, num_simulations=1000, minimum_reserve=2000.0)
    comp = apply_scenarios_and_compare(
        ds,
        scenarios=[
            ScenarioSpec(
                type="hire_employee",
                amount=3000.0,
                start_date=hire_date,
                cadence="biweekly",
                label="Junior Designer",
            )
        ],
        assumptions=assumptions,
    )
    # Before day 15, simulated and baseline balances are identical
    assert comp.simulated.daily_forecast[13].p50 == comp.baseline.daily_forecast[13].p50
    # On day 15 (index 14), salary hits
    assert comp.simulated.daily_forecast[14].p50 == pytest.approx(17000.0, abs=1e-2)
    # Day 29 (index 28), second biweekly salary hits
    assert comp.simulated.daily_forecast[28].p50 == pytest.approx(14000.0, abs=1e-2)


def test_combined_scenarios_and_reproducibility():
    datasets = generate_all_synthetic_businesses()
    agency = datasets["agency"]
    assumptions = ForecastAssumptions(seed=99, num_simulations=1000, minimum_reserve=8000.0)

    scenarios = [
        ScenarioSpec(type="purchase_equipment", amount=6000.0, start_date=agency.profile.as_of_date + timedelta(days=3)),
        ScenarioSpec(type="reduce_discretionary", percent_change=50.0, start_date=agency.profile.as_of_date + timedelta(days=1), duration_days=42),
    ]
    c1 = apply_scenarios_and_compare(agency, scenarios, assumptions)
    c2 = apply_scenarios_and_compare(agency, scenarios, assumptions)

    assert c1.simulated.summary.minimum_projected_balance_p50 == c2.simulated.summary.minimum_projected_balance_p50
    assert c1.simulated.summary.overall_shortfall_probability == c2.simulated.summary.overall_shortfall_probability
    assert [w.weather_condition for w in c1.simulated.weekly_weather] == [w.weather_condition for w in c2.simulated.weekly_weather]
    assert [pt.p50 for pt in c1.simulated.daily_forecast] == [pt.p50 for pt in c2.simulated.daily_forecast]
    assert [pt.p10 for pt in c1.simulated.daily_forecast] == [pt.p10 for pt in c2.simulated.daily_forecast]


def test_variable_operating_expenses_calibrated_deterministically():
    as_of = date(2026, 11, 25)
    txs = [
        Transaction(
            id=f"vx-{i}",
            date=as_of - timedelta(days=15 * (i + 1)),
            description="Freelance variable ops",
            amount=-2000.0,
            category="Contractors",
            counterparty="Freelance Network",
            is_recurring=False,
            transaction_type="supplier",
        )
        for i in range(6)
    ]
    ds = _make_simple_dataset(opening_cash=30000.0, transactions=txs)
    r1 = run_forecast(ds, ForecastAssumptions(seed=123, num_simulations=1000))
    r2 = run_forecast(ds, ForecastAssumptions(seed=123, num_simulations=1000))
    assert r1.daily_forecast[-1].p50 == r2.daily_forecast[-1].p50
    # Non-recurring operating expenses (>=3 records) should produce positive mean daily outflows
    assert sum(pt.mean_outflow for pt in r1.daily_forecast) > 0


def test_insufficient_historical_data_graceful_fallback():
    as_of = date(2026, 11, 25)
    ds = _make_simple_dataset(
        opening_cash=8000.0,
        transactions=[
            Transaction(
                id="t1",
                date=as_of - timedelta(days=1),
                description="Single tx",
                amount=500.0,
                category="Income",
                counterparty="One-off",
                transaction_type="income",
            )
        ],
        invoices=[
            Invoice(
                id="INV-X",
                client_name="New Client",
                issue_date=as_of - timedelta(days=5),
                due_date=as_of + timedelta(days=10),
                amount=3000.0,
                status="open",
                paid_date=None,
            )
        ],
    )
    res = run_forecast(ds, ForecastAssumptions(seed=42, num_simulations=1000))
    assert len(res.weekly_weather) == 6
    assert len(res.daily_forecast) == 42
    assert "Limited historical data detected" in res.summary.model_assumptions_note
