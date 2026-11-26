export type WeatherCondition =
  | "sunny"
  | "partly_cloudy"
  | "cloudy"
  | "rainy"
  | "stormy";

export type RiskTolerance = "conservative" | "balanced" | "aggressive";

export type ScenarioType =
  | "hire_employee"
  | "lose_biggest_client"
  | "delay_invoice"
  | "purchase_equipment"
  | "revenue_decline"
  | "reduce_discretionary"
  | "accelerate_invoice";

export interface BusinessProfile {
  id: string;
  name: string;
  industry: string;
  description: string;
  currency: string;
  as_of_date: string;
  opening_cash_balance: number;
  default_minimum_reserve: number;
  is_synthetic: boolean;
  data_source_label: string;
}

export interface Invoice {
  id: string;
  client_name: string;
  issue_date: string;
  due_date: string;
  amount: number;
  status: "paid" | "open" | "overdue";
  paid_date?: string | null;
  payment_terms_days: number;
  is_biggest_client: boolean;
}

export interface Transaction {
  id: string;
  date: string;
  description: string;
  amount: number;
  category: string;
  counterparty: string;
  is_recurring: boolean;
  transaction_type: string;
}

export interface ForecastAssumptions {
  horizon_days: number;
  num_simulations: number;
  minimum_reserve: number;
  risk_tolerance: RiskTolerance;
  seed: number;
}

export interface ScenarioSpec {
  id?: string;
  type: ScenarioType;
  label?: string;
  amount?: number;
  start_date?: string;
  duration_days?: number;
  cadence?: "weekly" | "biweekly" | "monthly";
  delay_days?: number;
  days_earlier?: number;
  percent_change?: number;
  invoice_id?: string;
  client_name?: string;
}

export interface DailyForecastPoint {
  day_index: number;
  date: string;
  deterministic_balance: number;
  p10: number;
  p50: number;
  p90: number;
  shortfall_probability: number;
  mean_inflow: number;
  mean_outflow: number;
  key_events: string[];
}

export interface WeeklyWeatherCard {
  week_number: number;
  start_date: string;
  end_date: string;
  projected_closing_balance: number;
  closing_p10: number;
  closing_p90: number;
  shortfall_probability: number;
  weather_condition: WeatherCondition;
  weather_label: string;
  risk_badge: string;
  primary_risk?: string | null;
}

export interface ForecastSummary {
  current_cash_balance: number;
  safe_to_spend: number;
  minimum_projected_balance_p50: number;
  minimum_projected_balance_p10: number;
  overall_shortfall_probability: number;
  earliest_shortage_date?: string | null;
  earliest_shortage_p50_date?: string | null;
  biggest_risk_summary: string;
  recommended_actions: string[];
  model_assumptions_note: string;
}

export interface ForecastResult {
  business_id: string;
  business_name: string;
  currency: string;
  as_of_date: string;
  is_synthetic: boolean;
  data_source_label: string;
  assumptions: ForecastAssumptions;
  summary: ForecastSummary;
  weekly_weather: WeeklyWeatherCard[];
  daily_forecast: DailyForecastPoint[];
  open_invoices: Invoice[];
  biggest_client_name?: string | null;
  biggest_client_share: number;
}

export interface ScenarioComparisonResult {
  baseline: ForecastResult;
  simulated: ForecastResult;
  applied_scenarios: ScenarioSpec[];
  delta_shortfall_probability: number;
  delta_min_balance_p50: number;
  delta_min_balance_p10: number;
  delta_safe_to_spend: number;
  delta_closing_balance: number;
  earliest_shortage_change: string;
}

export interface CopilotResponse {
  mode: "gemini" | "rule_based_fallback";
  answer: string;
  key_drivers: string[];
  recommended_actions: string[];
  suggested_scenarios: ScenarioSpec[];
  needs_clarification: boolean;
  clarification_question?: string | null;
  disclaimer: string;
}

export interface CSVValidationError {
  row_number: number;
  field: string;
  message: string;
}

export interface CSVUploadPreviewResponse {
  session_id: string;
  dataset_type: "transactions" | "invoices";
  total_rows: number;
  valid_rows: number;
  duplicate_rows: number;
  errors: CSVValidationError[];
  warnings: string[];
  preview_rows: Record<string, unknown>[];
  inferred_recurring_count: number;
  inferred_recurring_summary: string[];
  applied: boolean;
}

export interface BusinessOverview {
  profile: BusinessProfile;
  transaction_count: number;
  invoice_count: number;
  recent_transactions: Transaction[];
  invoices: Invoice[];
}

export interface BacktestMetrics {
  business_id: string;
  business_name: string;
  holdout_days: number;
  mc_p50_mae_cad: number;
  naive_mae_cad: number;
  mc_p50_rmse_cad: number;
  naive_rmse_cad: number;
  p10_p90_coverage_pct: number;
}
