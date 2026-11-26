import { useState } from "react";
import {
  CalendarClock,
  FastForward,
  Plus,
  RotateCcw,
  Scissors,
  Sparkles,
  TrendingDown,
  UserMinus,
  UserPlus,
  Wrench,
  X,
} from "lucide-react";
import type {
  Invoice,
  ScenarioComparisonResult,
  ScenarioSpec,
  ScenarioType,
} from "../types/cashcast";
import { cn, formatCAD, formatPercent } from "../lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "./ui/primitives";
import { ForecastChart } from "./ForecastChart";
import { WeatherIcon } from "./WeatherCard";

interface WhatIfSimulatorProps {
  asOfDate: string;
  openInvoices: Invoice[];
  biggestClientName?: string | null;
  scenarios: ScenarioSpec[];
  comparison: ScenarioComparisonResult | null;
  isLoading: boolean;
  minimumReserve: number;
  onAddScenario: (sc: ScenarioSpec) => void;
  onRemoveScenario: (index: number) => void;
  onReset: () => void;
  onAskNaturalLanguage: (question: string) => Promise<void>;
}

const PRESETS: {
  type: ScenarioType;
  title: string;
  subtitle: string;
  icon: typeof UserPlus;
}[] = [
  {
    type: "hire_employee",
    title: "Hire an Employee",
    subtitle: "Add recurring biweekly or monthly payroll",
    icon: UserPlus,
  },
  {
    type: "lose_biggest_client",
    title: "Lose Biggest Client",
    subtitle: "Drops future revenue while keeping issued invoices",
    icon: UserMinus,
  },
  {
    type: "delay_invoice",
    title: "Delay an Invoice",
    subtitle: "Shift an open invoice payment later",
    icon: CalendarClock,
  },
  {
    type: "purchase_equipment",
    title: "Purchase Equipment",
    subtitle: "Simulate a one-time capital outlay",
    icon: Wrench,
  },
  {
    type: "revenue_decline",
    title: "Revenue Decline",
    subtitle: "Stress-test a % drop in incoming revenue",
    icon: TrendingDown,
  },
  {
    type: "reduce_discretionary",
    title: "Cut Discretionary Spend",
    subtitle: "Trim non-essential monthly expenses",
    icon: Scissors,
  },
  {
    type: "accelerate_invoice",
    title: "Collect Invoice Earlier",
    subtitle: "Pull forward an open invoice payment",
    icon: FastForward,
  },
];

function addDaysIso(iso: string, days: number): string {
  const dt = new Date(`${iso}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + days);
  return dt.toISOString().slice(0, 10);
}

export function WhatIfSimulator({
  asOfDate,
  openInvoices,
  biggestClientName,
  scenarios,
  comparison,
  isLoading,
  minimumReserve,
  onAddScenario,
  onRemoveScenario,
  onReset,
  onAskNaturalLanguage,
}: WhatIfSimulatorProps) {
  const [selectedPreset, setSelectedPreset] = useState<ScenarioType>("hire_employee");
  const [amount, setAmount] = useState<string>("2800");
  const [cadence, setCadence] = useState<"weekly" | "biweekly" | "monthly">("biweekly");
  const [startDate, setStartDate] = useState<string>(addDaysIso(asOfDate, 7));
  const [durationDays, setDurationDays] = useState<string>("42");
  const [delayDays, setDelayDays] = useState<string>("14");
  const [percentChange, setPercentChange] = useState<string>("25");
  const [invoiceId, setInvoiceId] = useState<string>(openInvoices[0]?.id || "");
  const [nlQuery, setNlQuery] = useState<string>("");
  const [nlBusy, setNlBusy] = useState<boolean>(false);

  const handleSelectPreset = (type: ScenarioType) => {
    setSelectedPreset(type);
    if (type === "hire_employee") {
      setAmount("2800");
      setCadence("biweekly");
      setStartDate(addDaysIso(asOfDate, 7));
    } else if (type === "purchase_equipment") {
      setAmount("5000");
      setStartDate(addDaysIso(asOfDate, 3));
    } else if (type === "delay_invoice") {
      setDelayDays("14");
      setInvoiceId(openInvoices[0]?.id || "");
    } else if (type === "accelerate_invoice") {
      setDelayDays("7");
      setInvoiceId(openInvoices[0]?.id || "");
    } else if (type === "revenue_decline") {
      setPercentChange("25");
      setStartDate(addDaysIso(asOfDate, 1));
      setDurationDays("42");
    } else if (type === "reduce_discretionary") {
      setPercentChange("50");
      setStartDate(addDaysIso(asOfDate, 1));
      setDurationDays("42");
    } else if (type === "lose_biggest_client") {
      setStartDate(addDaysIso(asOfDate, 1));
    }
  };

  const handleAddConfigured = () => {
    const numAmt = Math.max(0, Number(amount) || 0);
    const numPct = Math.min(100, Math.max(0, Number(percentChange) || 0));
    const numDays = Math.max(1, Number(delayDays) || 7);
    const numDur = Math.max(1, Number(durationDays) || 42);

    switch (selectedPreset) {
      case "hire_employee":
        onAddScenario({
          type: "hire_employee",
          label: `Hire (${formatCAD(numAmt)}/${cadence})`,
          amount: numAmt,
          cadence,
          start_date: startDate,
        });
        break;
      case "lose_biggest_client":
        onAddScenario({
          type: "lose_biggest_client",
          label: `Lose ${biggestClientName || "Biggest Client"}`,
          client_name: biggestClientName || undefined,
          start_date: startDate,
        });
        break;
      case "delay_invoice":
        onAddScenario({
          type: "delay_invoice",
          label: `Delay Invoice +${numDays}d`,
          invoice_id: invoiceId || undefined,
          delay_days: numDays,
        });
        break;
      case "accelerate_invoice":
        onAddScenario({
          type: "accelerate_invoice",
          label: `Accelerate Invoice -${numDays}d`,
          invoice_id: invoiceId || undefined,
          days_earlier: numDays,
        });
        break;
      case "purchase_equipment":
        onAddScenario({
          type: "purchase_equipment",
          label: `Equipment (${formatCAD(numAmt)})`,
          amount: numAmt,
          start_date: startDate,
        });
        break;
      case "revenue_decline":
        onAddScenario({
          type: "revenue_decline",
          label: `-${numPct}% Revenue (${numDur}d)`,
          percent_change: numPct,
          start_date: startDate,
          duration_days: numDur,
        });
        break;
      case "reduce_discretionary":
        onAddScenario({
          type: "reduce_discretionary",
          label: `-${numPct}% Discretionary`,
          percent_change: numPct,
          start_date: startDate,
          duration_days: numDur,
        });
        break;
    }
  };

  const handleNlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!nlQuery.trim()) return;
    setNlBusy(true);
    try {
      await onAskNaturalLanguage(nlQuery.trim());
      setNlQuery("");
    } finally {
      setNlBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Natural Language Scenario Bar */}
      <Card>
        <CardContent className="p-4 sm:p-5">
          <form onSubmit={handleNlSubmit} className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Sparkles className="absolute left-3.5 top-3 h-4 w-4 text-blue-600" />
              <input
                type="text"
                value={nlQuery}
                onChange={(e) => setNlQuery(e.target.value)}
                placeholder='Ask in plain language, e.g. "What if my client pays 3 weeks late?" or "Hire at $2,500 biweekly"'
                className="w-full rounded-xl border border-slate-300 bg-white pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
              />
            </div>
            <Button type="submit" variant="primary" disabled={nlBusy || !nlQuery.trim()}>
              {nlBusy ? "Interpreting..." : "Translate & Simulate"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Preset Selector + Parameter Editor */}
        <Card className="lg:col-span-5">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Build What-If Scenario</CardTitle>
              <p className="text-xs text-slate-500 mt-1">
                Combine multiple decisions without changing your underlying data.
              </p>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {PRESETS.map((p) => {
                const Icon = p.icon;
                const active = selectedPreset === p.type;
                return (
                  <button
                    key={p.type}
                    type="button"
                    onClick={() => handleSelectPreset(p.type)}
                    className={cn(
                      "flex items-start gap-2.5 rounded-xl border p-2.5 text-left transition-all cursor-pointer",
                      active
                        ? "border-blue-600 bg-blue-50/70 ring-1 ring-blue-600"
                        : "border-slate-200 hover:bg-slate-50"
                    )}
                  >
                    <Icon
                      className={cn(
                        "h-4 w-4 mt-0.5 shrink-0",
                        active ? "text-blue-700" : "text-slate-500"
                      )}
                    />
                    <div>
                      <p className="text-xs font-semibold text-slate-900">{p.title}</p>
                      <p className="text-[11px] text-slate-500 leading-tight mt-0.5">
                        {p.subtitle}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Editable Parameter Controls */}
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-3">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Scenario Parameters
              </p>

              {(selectedPreset === "hire_employee" ||
                selectedPreset === "purchase_equipment") && (
                <div className="grid grid-cols-2 gap-3">
                  <label className="text-xs text-slate-700">
                    Amount (CAD)
                    <input
                      type="number"
                      min={0}
                      step={100}
                      value={amount}
                      onChange={(e) => setAmount(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                    />
                  </label>
                  <label className="text-xs text-slate-700">
                    {selectedPreset === "hire_employee" ? "Start Date" : "Purchase Date"}
                    <input
                      type="date"
                      value={startDate}
                      onChange={(e) => setStartDate(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                    />
                  </label>
                  {selectedPreset === "hire_employee" && (
                    <label className="text-xs text-slate-700 col-span-2">
                      Pay Cadence
                      <select
                        value={cadence}
                        onChange={(e) =>
                          setCadence(e.target.value as "weekly" | "biweekly" | "monthly")
                        }
                        className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                      >
                        <option value="biweekly">Biweekly</option>
                        <option value="monthly">Monthly</option>
                        <option value="weekly">Weekly</option>
                      </select>
                    </label>
                  )}
                </div>
              )}

              {selectedPreset === "lose_biggest_client" && (
                <div className="space-y-2">
                  <p className="text-xs text-slate-600">
                    Target client:{" "}
                    <span className="font-semibold text-slate-900">
                      {biggestClientName || "Top revenue client"}
                    </span>
                    . Already-issued open invoices remain collectible.
                  </p>
                  <label className="block text-xs text-slate-700">
                    Effective Date
                    <input
                      type="date"
                      value={startDate}
                      onChange={(e) => setStartDate(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                    />
                  </label>
                </div>
              )}

              {(selectedPreset === "delay_invoice" ||
                selectedPreset === "accelerate_invoice") && (
                <div className="grid grid-cols-1 gap-3">
                  <label className="text-xs text-slate-700">
                    Target Open Invoice
                    <select
                      value={invoiceId}
                      onChange={(e) => setInvoiceId(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                    >
                      {openInvoices.length === 0 ? (
                        <option value="">No open invoices available</option>
                      ) : (
                        openInvoices.map((inv) => (
                          <option key={inv.id} value={inv.id}>
                            {inv.client_name} ({formatCAD(inv.amount)} · due {inv.due_date})
                          </option>
                        ))
                      )}
                    </select>
                  </label>
                  <label className="text-xs text-slate-700">
                    {selectedPreset === "delay_invoice" ? "Delay (Days)" : "Days Earlier"}
                    <input
                      type="number"
                      min={1}
                      max={90}
                      value={delayDays}
                      onChange={(e) => setDelayDays(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                    />
                  </label>
                </div>
              )}

              {(selectedPreset === "revenue_decline" ||
                selectedPreset === "reduce_discretionary") && (
                <div className="grid grid-cols-3 gap-2.5">
                  <label className="text-xs text-slate-700">
                    {selectedPreset === "revenue_decline" ? "Drop (%)" : "Cut (%)"}
                    <input
                      type="number"
                      min={1}
                      max={100}
                      value={percentChange}
                      onChange={(e) => setPercentChange(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                    />
                  </label>
                  <label className="text-xs text-slate-700">
                    Start Date
                    <input
                      type="date"
                      value={startDate}
                      onChange={(e) => setStartDate(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                    />
                  </label>
                  <label className="text-xs text-slate-700">
                    Days
                    <input
                      type="number"
                      min={1}
                      max={90}
                      value={durationDays}
                      onChange={(e) => setDurationDays(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                    />
                  </label>
                </div>
              )}

              <Button
                type="button"
                variant="primary"
                className="w-full"
                onClick={handleAddConfigured}
                disabled={
                  isLoading ||
                  ((selectedPreset === "delay_invoice" ||
                    selectedPreset === "accelerate_invoice") &&
                    openInvoices.length === 0)
                }
              >
                <Plus className="h-4 w-4" />
                Add to Simulation
              </Button>
            </div>

            {/* Active Combined Scenarios */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <p className="text-xs font-semibold text-slate-700">
                  Active Scenarios ({scenarios.length})
                </p>
                {scenarios.length > 0 && (
                  <Button type="button" variant="ghost" size="sm" onClick={onReset}>
                    <RotateCcw className="h-3.5 w-3.5" />
                    Reset
                  </Button>
                )}
              </div>
              {scenarios.length === 0 ? (
                <p className="text-xs text-slate-500 rounded-xl border border-dashed border-slate-300 p-3 text-center">
                  No scenarios added yet. Pick a decision above or type a question.
                </p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {scenarios.map((sc, idx) => (
                    <span
                      key={`${sc.type}-${idx}`}
                      className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 border border-blue-200 px-3 py-1 text-xs font-medium text-blue-900"
                    >
                      {sc.label || sc.type}
                      <button
                        type="button"
                        onClick={() => onRemoveScenario(idx)}
                        aria-label={`Remove ${sc.label || sc.type}`}
                        className="rounded-full p-0.5 hover:bg-blue-200/70 cursor-pointer"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Baseline vs Simulated Impact */}
        <Card className="lg:col-span-7">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Baseline vs. Simulated Impact</CardTitle>
              <p className="text-xs text-slate-500 mt-1">
                Paired Monte Carlo seeds keep random noise constant for fair comparison.
              </p>
            </div>
            {isLoading && <Badge variant="primary">Simulating...</Badge>}
          </CardHeader>
          <CardContent className="space-y-5">
            {comparison ? (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                    <p className="text-[11px] text-slate-500">Shortfall Risk Delta</p>
                    <p
                      className={cn(
                        "text-lg font-bold mt-0.5",
                        comparison.delta_shortfall_probability > 0.005
                          ? "text-rose-700"
                          : comparison.delta_shortfall_probability < -0.005
                          ? "text-emerald-700"
                          : "text-slate-900"
                      )}
                    >
                      {comparison.delta_shortfall_probability >= 0 ? "+" : ""}
                      {(comparison.delta_shortfall_probability * 100).toFixed(1)} pp
                    </p>
                    <p className="text-[11px] text-slate-500">
                      Now {formatPercent(comparison.simulated.summary.overall_shortfall_probability)}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                    <p className="text-[11px] text-slate-500">Min Cash (P50) Delta</p>
                    <p
                      className={cn(
                        "text-lg font-bold mt-0.5",
                        comparison.delta_min_balance_p50 < 0
                          ? "text-rose-700"
                          : comparison.delta_min_balance_p50 > 0
                          ? "text-emerald-700"
                          : "text-slate-900"
                      )}
                    >
                      {formatCAD(comparison.delta_min_balance_p50, true)}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      Now {formatCAD(comparison.simulated.summary.minimum_projected_balance_p50)}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                    <p className="text-[11px] text-slate-500">Safe-to-Spend</p>
                    <p className="text-lg font-bold text-slate-900 mt-0.5">
                      {formatCAD(comparison.simulated.summary.safe_to_spend)}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      {formatCAD(comparison.delta_safe_to_spend, true)} vs base
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                    <p className="text-[11px] text-slate-500">6-Week Closing</p>
                    <p className="text-lg font-bold text-slate-900 mt-0.5">
                      {formatCAD(comparison.delta_closing_balance, true)}
                    </p>
                    <p className="text-[11px] text-slate-500">Median Day 42 change</p>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs text-slate-700">
                  <span className="font-semibold text-slate-900">Earliest Shortage: </span>
                  {comparison.earliest_shortage_change}
                </div>

                <ForecastChart
                  baselineDaily={comparison.baseline.daily_forecast}
                  simulatedDaily={comparison.simulated.daily_forecast}
                  minimumReserve={minimumReserve}
                />

                {/* Updated 6-Week Weather Strip */}
                <div>
                  <p className="text-xs font-semibold text-slate-700 mb-2">
                    Updated Six-Week Weather
                  </p>
                  <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
                    {comparison.simulated.weekly_weather.map((wk) => (
                      <div
                        key={wk.week_number}
                        className="rounded-xl border border-slate-200 bg-slate-50/70 p-2.5 text-center"
                      >
                        <p className="text-[11px] font-semibold text-slate-600">
                          Wk {wk.week_number}
                        </p>
                        <WeatherIcon
                          condition={wk.weather_condition}
                          className="h-5 w-5 mx-auto my-1.5"
                        />
                        <p className="text-[11px] font-medium text-slate-900">
                          {wk.weather_label}
                        </p>
                        <p className="text-[10px] text-slate-500">
                          {formatPercent(wk.shortfall_probability)}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            ) : (
              <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
                Add one or more scenarios on the left to compare baseline vs. simulated cash weather.
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
