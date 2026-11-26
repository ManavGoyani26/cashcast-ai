from __future__ import annotations

from datetime import date
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


WeatherCondition = Literal["sunny", "partly_cloudy", "cloudy", "rainy", "stormy"]
RiskTolerance = Literal["conservative", "balanced", "aggressive"]
ScenarioType = Literal[
    "hire_employee",
    "lose_biggest_client",
    "delay_invoice",
    "purchase_equipment",
    "revenue_decline",
    "reduce_discretionary",
    "accelerate_invoice",
]


class BusinessProfile(BaseModel):
    id: str
    name: str
    industry: str
    description: str
    currency: str = "CAD"
    as_of_date: date
    opening_cash_balance: float
    default_minimum_reserve: float = 5000.0
    is_synthetic: bool = True
    data_source_label: str = "Synthetic Demonstration Data (CAD)"


class Transaction(BaseModel):
    id: str
    date: date
    description: str
    amount: float  # positive = inflow, negative = outflow
    category: str
    counterparty: str
    is_recurring: bool = False
    transaction_type: Literal[
        "income",
        "payroll",
        "rent",
        "tax",
        "supplier",
        "discretionary",
        "equipment",
        "expense",
    ] = "expense"


class Invoice(BaseModel):
    id: str
    client_name: str
    issue_date: date
    due_date: date
    amount: float = Field(gt=0)
    status: Literal["paid", "open", "overdue"]
    paid_date: Optional[date] = None
    payment_terms_days: int = 30
    is_biggest_client: bool = False


class RecurringItem(BaseModel):
    id: str
    name: str
    direction: Literal["inflow", "outflow"]
    amount: float = Field(gt=0)
    cadence: Literal["daily", "weekly", "biweekly", "monthly", "quarterly"]
    next_date: date
    category: str
    counterparty: str
    is_discretionary: bool = False
    # 1.0 = deterministic obligation/commitment; < 1.0 = uncertain/lumpy
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class BusinessDataset(BaseModel):
    profile: BusinessProfile
    transactions: list[Transaction]
    invoices: list[Invoice]
    recurring_items: list[RecurringItem]


class ForecastAssumptions(BaseModel):
    horizon_days: int = Field(default=42, ge=7, le=90)
    num_simulations: int = Field(default=1000, ge=1000, le=5000)
    minimum_reserve: float = Field(default=5000.0, ge=0.0, le=100000000.0)
    risk_tolerance: RiskTolerance = "balanced"
    seed: int = Field(default=42, ge=0, le=2147483647)


class ScenarioSpec(BaseModel):
    id: Optional[str] = None
    type: ScenarioType
    label: Optional[str] = None
    # Parameters used by specific scenario types
    amount: Optional[float] = Field(default=None, ge=0.0)
    start_date: Optional[date] = None
    duration_days: Optional[int] = Field(default=None, ge=1, le=365)
    cadence: Optional[Literal["weekly", "biweekly", "monthly"]] = "biweekly"
    delay_days: Optional[int] = Field(default=None, ge=1, le=180)
    days_earlier: Optional[int] = Field(default=None, ge=1, le=180)
    percent_change: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    invoice_id: Optional[str] = None
    client_name: Optional[str] = None


class DailyForecastPoint(BaseModel):
    day_index: int
    date: date
    deterministic_balance: float
    p10: float
    p50: float
    p90: float
    shortfall_probability: float
    mean_inflow: float
    mean_outflow: float
    key_events: list[str] = Field(default_factory=list)


class WeeklyWeatherCard(BaseModel):
    week_number: int
    start_date: date
    end_date: date
    projected_closing_balance: float
    closing_p10: float
    closing_p90: float
    shortfall_probability: float
    weather_condition: WeatherCondition
    weather_label: str
    risk_badge: str
    primary_risk: Optional[str] = None


class ForecastSummary(BaseModel):
    current_cash_balance: float
    safe_to_spend: float
    minimum_projected_balance_p50: float
    minimum_projected_balance_p10: float
    overall_shortfall_probability: float
    earliest_shortage_date: Optional[date] = None
    earliest_shortage_p50_date: Optional[date] = None
    biggest_risk_summary: str
    recommended_actions: list[str]
    model_assumptions_note: str


class ForecastResult(BaseModel):
    business_id: str
    business_name: str
    currency: str = "CAD"
    as_of_date: date
    is_synthetic: bool
    data_source_label: str
    assumptions: ForecastAssumptions
    summary: ForecastSummary
    weekly_weather: list[WeeklyWeatherCard]
    daily_forecast: list[DailyForecastPoint]
    open_invoices: list[Invoice]
    biggest_client_name: Optional[str] = None
    biggest_client_share: float = 0.0


class ScenarioComparisonResult(BaseModel):
    baseline: ForecastResult
    simulated: ForecastResult
    applied_scenarios: list[ScenarioSpec]
    delta_shortfall_probability: float
    delta_min_balance_p50: float
    delta_min_balance_p10: float
    delta_safe_to_spend: float
    delta_closing_balance: float
    earliest_shortage_change: str


SessionIdStr = Field(min_length=12, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ForecastRequest(BaseModel):
    business_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    session_id: Optional[str] = Field(
        default=None, min_length=12, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )
    assumptions: Optional[ForecastAssumptions] = None


class SimulateRequest(BaseModel):
    business_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    session_id: Optional[str] = Field(
        default=None, min_length=12, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )
    assumptions: Optional[ForecastAssumptions] = None
    scenarios: list[ScenarioSpec] = Field(default_factory=list, max_length=10)


class CopilotExplainRequest(BaseModel):
    business_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    session_id: Optional[str] = Field(
        default=None, min_length=12, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )
    question: Optional[str] = Field(default=None, max_length=500)
    prior_question: Optional[str] = Field(default=None, max_length=500)
    pending_clarification: Optional[str] = Field(default=None, max_length=500)
    assumptions: Optional[ForecastAssumptions] = None
    scenarios: list[ScenarioSpec] = Field(default_factory=list, max_length=10)


class CopilotResponse(BaseModel):
    mode: Literal["gemini", "rule_based_fallback"]
    answer: str
    key_drivers: list[str]
    recommended_actions: list[str]
    suggested_scenarios: list[ScenarioSpec] = Field(default_factory=list)
    needs_clarification: bool = False
    clarification_question: Optional[str] = None
    disclaimer: str = (
        "CashCast AI provides probabilistic cash flow estimates based on historical patterns "
        "and stated assumptions. Outputs are informational only and not guaranteed financial advice."
    )


class CSVValidationError(BaseModel):
    row_number: int
    field: str
    message: str


class CSVUploadPreviewResponse(BaseModel):
    session_id: str
    dataset_type: Literal["transactions", "invoices"]
    total_rows: int
    valid_rows: int
    duplicate_rows: int
    errors: list[CSVValidationError]
    warnings: list[str]
    preview_rows: list[dict[str, Any]]
    inferred_recurring_count: int = 0
    inferred_recurring_summary: list[str] = Field(default_factory=list)
    applied: bool = False
