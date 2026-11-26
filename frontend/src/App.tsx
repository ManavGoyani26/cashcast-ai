import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  CloudSun,
  Database,
  HelpCircle,
  Info,
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
  TrendingUp,
  Wallet,
} from "lucide-react";
import type {
  BacktestMetrics,
  BusinessOverview,
  BusinessProfile,
  CopilotResponse,
  ForecastAssumptions,
  ForecastResult,
  ScenarioComparisonResult,
  ScenarioSpec,
} from "./types/cashcast";
import { api } from "./lib/api";
import { cn, formatCAD, formatPercent } from "./lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "./components/ui/primitives";
import { WeatherCard } from "./components/WeatherCard";
import { ForecastChart } from "./components/ForecastChart";
import { WhatIfSimulator } from "./components/WhatIfSimulator";
import { CopilotPanel } from "./components/CopilotPanel";
import { DataManagement } from "./components/DataManagement";
import { QuickStartModal } from "./components/QuickStartModal";

type ActiveTab = "forecast" | "simulator" | "data";

function createSessionId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `sess-${crypto.randomUUID()}`;
  }
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return `sess-${Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")}`;
}

export function App() {
  const [sessionId] = useState<string>(() => createSessionId());
  const [activeTab, setActiveTab] = useState<ActiveTab>("forecast");
  const [businesses, setBusinesses] = useState<BusinessProfile[]>([]);
  const [selectedBusinessId, setSelectedBusinessId] = useState<string>("agency");
  const [assumptions, setAssumptions] = useState<ForecastAssumptions>({
    horizon_days: 42,
    num_simulations: 1000,
    minimum_reserve: 8000,
    risk_tolerance: "balanced",
    seed: 42,
  });

  const [forecast, setForecast] = useState<ForecastResult | null>(null);
  const [overview, setOverview] = useState<BusinessOverview | null>(null);
  const [backtest, setBacktest] = useState<BacktestMetrics | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioSpec[]>([]);
  const [comparison, setComparison] = useState<ScenarioComparisonResult | null>(null);
  const [copilotResp, setCopilotResp] = useState<CopilotResponse | null>(null);
  const [pendingClarification, setPendingClarification] = useState<{
    priorQuestion: string;
    prompt: string;
  } | null>(null);

  const [selectedWeek, setSelectedWeek] = useState<number | null>(null);
  const [detailsExpanded, setDetailsExpanded] = useState<boolean>(true);
  const [quickStartOpen, setQuickStartOpen] = useState<boolean>(false);
  const [coldStartNotice, setColdStartNotice] = useState<boolean>(false);
  const [loadingForecast, setLoadingForecast] = useState<boolean>(false);
  const [loadingSim, setLoadingSim] = useState<boolean>(false);
  const [loadingCopilot, setLoadingCopilot] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadBusinesses = useCallback(async () => {
    setErrorMsg(null);
    setLoadingForecast(true);
    try {
      const list = await api.getBusinesses();
      setBusinesses(list);
      const first = list.find((b) => b.id === "agency") || list[0];
      if (first) {
        setSelectedBusinessId(first.id);
        setAssumptions((prev) => ({
          ...prev,
          minimum_reserve: first.default_minimum_reserve,
        }));
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Unable to reach the CashCast backend API. If hosted on a free tier, it may still be waking up."
      );
      setLoadingForecast(false);
    }
  }, []);

  // Load business list on mount
  useEffect(() => {
    loadBusinesses();
  }, [loadBusinesses]);

  // Show calm cold-start notice if initial forecast takes > 2.5s
  useEffect(() => {
    if (!loadingForecast || forecast !== null) {
      setColdStartNotice(false);
      return;
    }
    const timer = window.setTimeout(() => setColdStartNotice(true), 2500);
    return () => window.clearTimeout(timer);
  }, [loadingForecast, forecast]);

  const refreshAll = useCallback(
    async (bizId: string, curAssumptions: ForecastAssumptions, curScenarios: ScenarioSpec[]) => {
      setLoadingForecast(true);
      setErrorMsg(null);
      try {
        const [fc, ov, bt] = await Promise.all([
          api.runForecast(bizId, curAssumptions, sessionId),
          api.getBusinessOverview(bizId, sessionId),
          api.getBacktest(bizId),
        ]);
        setForecast(fc);
        setOverview(ov);
        setBacktest(bt);

        if (curScenarios.length > 0) {
          setLoadingSim(true);
          const sim = await api.simulateScenarios(bizId, curScenarios, curAssumptions, sessionId);
          setComparison(sim);
          setLoadingSim(false);
        } else {
          setComparison(null);
        }

        // Refresh contextual copilot summary
        setLoadingCopilot(true);
        const cop = await api.askCopilot({
          businessId: bizId,
          scenarios: curScenarios,
          assumptions: curAssumptions,
          sessionId,
        });
        setCopilotResp(cop);
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Failed to load forecast.");
      } finally {
        setLoadingForecast(false);
        setLoadingSim(false);
        setLoadingCopilot(false);
      }
    },
    [sessionId]
  );

  useEffect(() => {
    if (!selectedBusinessId) return;
    refreshAll(selectedBusinessId, assumptions, scenarios);
  }, [selectedBusinessId, assumptions, refreshAll]); // scenarios handled separately to avoid double copilot triggers

  const handleSelectBusiness = (id: string) => {
    const prof = businesses.find((b) => b.id === id);
    setSelectedBusinessId(id);
    setScenarios([]);
    setComparison(null);
    setSelectedWeek(null);
    if (prof) {
      setAssumptions((prev) => ({
        ...prev,
        minimum_reserve: prof.default_minimum_reserve,
      }));
    }
  };

  const runScenariosUpdate = async (nextScenarios: ScenarioSpec[]) => {
    setScenarios(nextScenarios);
    if (nextScenarios.length === 0) {
      setComparison(null);
      setLoadingCopilot(true);
      try {
        const cop = await api.askCopilot({
          businessId: selectedBusinessId,
          assumptions,
          sessionId,
        });
        setCopilotResp(cop);
      } finally {
        setLoadingCopilot(false);
      }
      return;
    }

    setLoadingSim(true);
    setLoadingCopilot(true);
    try {
      const sim = await api.simulateScenarios(
        selectedBusinessId,
        nextScenarios,
        assumptions,
        sessionId
      );
      setComparison(sim);
      const cop = await api.askCopilot({
        businessId: selectedBusinessId,
        scenarios: nextScenarios,
        assumptions,
        sessionId,
      });
      setCopilotResp(cop);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setLoadingSim(false);
      setLoadingCopilot(false);
    }
  };

  const handleAskCopilot = async (question: string, isQuickSuggest = false) => {
    setLoadingCopilot(true);
    try {
      const usePrior = !isQuickSuggest && pendingClarification ? pendingClarification : null;
      const resp = await api.askCopilot({
        businessId: selectedBusinessId,
        question,
        priorQuestion: usePrior?.priorQuestion,
        pendingClarification: usePrior?.prompt,
        scenarios,
        assumptions,
        sessionId,
      });
      setCopilotResp(resp);
      if (resp.needs_clarification && resp.clarification_question) {
        setPendingClarification({
          priorQuestion: usePrior ? `${usePrior.priorQuestion}. ${question}` : question,
          prompt: resp.clarification_question,
        });
      } else {
        setPendingClarification(null);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Copilot request failed.");
    } finally {
      setLoadingCopilot(false);
    }
  };

  const handleNaturalLanguageSimulate = async (question: string) => {
    setLoadingCopilot(true);
    try {
      const resp = await api.askCopilot({
        businessId: selectedBusinessId,
        question,
        priorQuestion: pendingClarification?.priorQuestion,
        pendingClarification: pendingClarification?.prompt,
        scenarios,
        assumptions,
        sessionId,
      });
      setCopilotResp(resp);
      if (resp.needs_clarification && resp.clarification_question) {
        setPendingClarification({
          priorQuestion: pendingClarification
            ? `${pendingClarification.priorQuestion}. ${question}`
            : question,
          prompt: resp.clarification_question,
        });
      } else {
        setPendingClarification(null);
      }
      if (resp.suggested_scenarios.length > 0 && !resp.needs_clarification) {
        const combined = [...scenarios, ...resp.suggested_scenarios];
        await runScenariosUpdate(combined);
      }
    } finally {
      setLoadingCopilot(false);
    }
  };

  const handleResetSession = async () => {
    await api.resetSession(sessionId, selectedBusinessId);
    setScenarios([]);
    setComparison(null);
    await refreshAll(selectedBusinessId, assumptions, []);
  };

  const filteredDailyRows = useMemo(() => {
    if (!forecast) return [];
    if (selectedWeek === null) return forecast.daily_forecast;
    const start = (selectedWeek - 1) * 7;
    return forecast.daily_forecast.slice(start, start + 7);
  }, [forecast, selectedWeek]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-xs">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-3 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-700 text-white shadow-xs">
                <CloudSun className="h-5 w-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-base font-bold tracking-tight text-slate-900 whitespace-nowrap">
                    CashCast AI
                  </h1>
                  <Badge
                    variant={forecast?.is_synthetic === false ? "success" : "primary"}
                    className="whitespace-nowrap"
                  >
                    <span className="sm:hidden">
                      {forecast?.is_synthetic === false ? "Session CSV" : "Demo Data (CAD)"}
                    </span>
                    <span className="hidden sm:inline">
                      {forecast?.data_source_label || "Synthetic Demonstration Data (CAD)"}
                    </span>
                  </Badge>
                </div>
                <p className="hidden sm:block text-xs text-slate-500">
                  Your business has a financial forecast, not just a bank balance.
                </p>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Business Switcher */}
            <label className="sr-only" htmlFor="business-select">
              Select demo business
            </label>
            <select
              id="business-select"
              value={selectedBusinessId}
              onChange={(e) => handleSelectBusiness(e.target.value)}
              className="w-full sm:w-auto min-w-[210px] rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 focus:border-blue-600 focus:outline-none"
            >
              {businesses.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name} ({b.industry})
                </option>
              ))}
            </select>

            {/* Primary Nav Tabs */}
            <nav className="inline-flex w-full sm:w-auto justify-between sm:justify-start rounded-xl bg-slate-100 p-1" aria-label="Views">
              <button
                type="button"
                onClick={() => setActiveTab("forecast")}
                className={cn(
                  "inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 sm:px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors cursor-pointer",
                  activeTab === "forecast"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                )}
              >
                <TrendingUp className="h-3.5 w-3.5 shrink-0" />
                Forecast
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("simulator")}
                className={cn(
                  "inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 sm:px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors cursor-pointer",
                  activeTab === "simulator"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                )}
              >
                <SlidersHorizontal className="h-3.5 w-3.5 shrink-0" />
                <span>What-If</span>
                <span className="hidden sm:inline">Simulator</span>
                {scenarios.length > 0 && (
                  <span className="rounded-full bg-blue-600 text-white px-1.5 text-[10px]">
                    {scenarios.length}
                  </span>
                )}
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("data")}
                className={cn(
                  "inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 sm:px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors cursor-pointer",
                  activeTab === "data"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                )}
              >
                <Database className="h-3.5 w-3.5 shrink-0" />
                <span>Data</span>
                <span className="hidden sm:inline">&amp; Settings</span>
              </button>
            </nav>

            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setQuickStartOpen(true)}
                className="whitespace-nowrap"
              >
                <HelpCircle className="h-3.5 w-3.5" />
                Quick Start
              </Button>
              {scenarios.length > 0 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={handleResetSession}
                  title="Reset demo to default state"
                  className="whitespace-nowrap"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span className="hidden md:inline">Reset Demo</span>
                </Button>
              )}
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 sm:px-6 py-6 space-y-6">
        {errorMsg && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() =>
                businesses.length === 0
                  ? loadBusinesses()
                  : refreshAll(selectedBusinessId, assumptions, scenarios)
              }
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </Button>
          </div>
        )}

        {!forecast && loadingForecast && !errorMsg && (
          <Card>
            <CardContent className="p-8 text-center space-y-2">
              <p className="text-sm font-semibold text-slate-900 animate-pulse">
                Calculating your six-week cash weather forecast...
              </p>
              {coldStartNotice && (
                <p className="text-xs text-slate-500 max-w-md mx-auto">
                  The free-tier backend is waking from sleep. First load can take 20–40 seconds—thank you for waiting.
                </p>
              )}
            </CardContent>
          </Card>
        )}

        {activeTab === "forecast" && forecast && (
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
            {/* Main Forecast Column */}
            <div className="xl:col-span-8 space-y-6">
              {/* Top KPI Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <Card>
                  <CardContent className="p-5">
                    <div className="flex items-center justify-between text-xs text-slate-500">
                      <span>Current Cash Balance</span>
                      <Wallet className="h-4 w-4 text-slate-400" />
                    </div>
                    <p className="text-2xl font-bold tracking-tight text-slate-900 mt-1.5">
                      {formatCAD(forecast.summary.current_cash_balance)}
                    </p>
                    <p className="text-[11px] text-slate-500 mt-1">
                      As of {forecast.as_of_date} · {forecast.currency}
                    </p>
                  </CardContent>
                </Card>

                <Card className="border-blue-200/80 bg-gradient-to-b from-blue-50/40 to-white">
                  <CardContent className="p-5">
                    <div className="flex items-center justify-between text-xs text-blue-900 font-medium">
                      <span>Estimated Safe-to-Spend</span>
                      <Badge variant="primary">{assumptions.risk_tolerance}</Badge>
                    </div>
                    <p className="text-2xl font-bold tracking-tight text-blue-950 mt-1.5">
                      {formatCAD(forecast.summary.safe_to_spend)}
                    </p>
                    <p className="text-[11px] text-slate-600 mt-1">
                      Above {formatCAD(assumptions.minimum_reserve)} minimum reserve
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="p-5">
                    <div className="flex items-center justify-between text-xs text-slate-500">
                      <span>6-Week Shortfall Probability</span>
                      {loadingForecast && <Badge variant="default">Updating</Badge>}
                    </div>
                    <p
                      className={cn(
                        "text-2xl font-bold tracking-tight mt-1.5",
                        forecast.summary.overall_shortfall_probability >= 0.3
                          ? "text-rose-700"
                          : forecast.summary.overall_shortfall_probability >= 0.15
                          ? "text-amber-700"
                          : "text-emerald-700"
                      )}
                    >
                      {formatPercent(forecast.summary.overall_shortfall_probability)}
                    </p>
                    <p className="text-[11px] text-slate-500 mt-1">
                      Min P50: {formatCAD(forecast.summary.minimum_projected_balance_p50)} (P10:{" "}
                      {formatCAD(forecast.summary.minimum_projected_balance_p10)})
                    </p>
                  </CardContent>
                </Card>
              </div>

              {/* Six-Week Cash Weather Cards */}
              <section aria-labelledby="weather-heading" className="space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <h2
                      id="weather-heading"
                      className="text-base font-semibold text-slate-900"
                    >
                      Six-Week Cash Weather Forecast
                    </h2>
                    <p className="text-xs text-slate-500">
                      Weekly risk reflects the probability of a negative balance on any day during that week.
                    </p>
                  </div>
                  <div className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
                    <Info className="h-3.5 w-3.5 shrink-0" />
                    <span>Thresholds (&lt;5%, 5–15%, 15–30%, 30–50%, ≥50%) are model assumptions.</span>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
                  {forecast.weekly_weather.map((wk) => (
                    <WeatherCard
                      key={wk.week_number}
                      week={wk}
                      selected={selectedWeek === wk.week_number}
                      onSelect={() =>
                        setSelectedWeek((prev) =>
                          prev === wk.week_number ? null : wk.week_number
                        )
                      }
                    />
                  ))}
                </div>
              </section>

              {/* Biggest Risk & Recommended Actions */}
              <Card
                className={cn(
                  "border",
                  forecast.summary.overall_shortfall_probability >= 0.15
                    ? "border-amber-200 bg-amber-50/40"
                    : "border-emerald-200 bg-emerald-50/30"
                )}
              >
                <CardContent className="p-5 space-y-3">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900">
                      Key Risk & Recommended Actions
                    </h3>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setActiveTab("simulator")}
                    >
                      Test Fixes in Simulator
                    </Button>
                  </div>
                  <p className="text-sm text-slate-800">
                    {forecast.summary.biggest_risk_summary}
                  </p>
                  <ul className="space-y-1.5 pt-1">
                    {forecast.summary.recommended_actions.map((act, i) => (
                      <li key={i} className="text-xs text-slate-700 flex items-start gap-2">
                        <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-slate-900 text-white text-[10px] font-bold mt-0.5">
                          {i + 1}
                        </span>
                        <span>{act}</span>
                      </li>
                    ))}
                  </ul>
                </CardContent>
              </Card>

              {/* Expandable Forecast Trajectory & Daily Ledger */}
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <div>
                    <CardTitle>42-Day Cash Trajectory & Uncertainty Band</CardTitle>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Shaded band shows P10 (downside) to P90 (upside) across {forecast.assumptions.num_simulations.toLocaleString()} Monte Carlo paths.
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setDetailsExpanded((v) => !v)}
                  >
                    {detailsExpanded ? (
                      <>
                        Hide Details <ChevronUp className="h-4 w-4" />
                      </>
                    ) : (
                      <>
                        Expand Details <ChevronDown className="h-4 w-4" />
                      </>
                    )}
                  </Button>
                </CardHeader>

                {detailsExpanded && (
                  <CardContent className="space-y-5">
                    <ForecastChart
                      baselineDaily={forecast.daily_forecast}
                      minimumReserve={assumptions.minimum_reserve}
                    />

                    {/* Open Invoices + Daily Breakdown */}
                    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 pt-2">
                      <div className="lg:col-span-5 space-y-2">
                        <p className="text-xs font-semibold text-slate-700">
                          Open Collectible Invoices ({forecast.open_invoices.length})
                        </p>
                        {forecast.open_invoices.length === 0 ? (
                          <p className="text-xs text-slate-500 rounded-xl border border-slate-200 p-3">
                            No open B2B invoices; forecast is driven by daily sales & recurring items.
                          </p>
                        ) : (
                          <div className="space-y-2">
                            {forecast.open_invoices.map((inv) => (
                              <div
                                key={inv.id}
                                className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs"
                              >
                                <div>
                                  <p className="font-semibold text-slate-900">
                                    {inv.client_name}
                                  </p>
                                  <p className="text-[11px] text-slate-500">
                                    Due {inv.due_date} · {inv.status}
                                  </p>
                                </div>
                                <span className="font-bold text-slate-900">
                                  {formatCAD(inv.amount)}
                                </span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>

                      <div className="lg:col-span-7 space-y-2">
                        <div className="flex items-center justify-between">
                          <p className="text-xs font-semibold text-slate-700">
                            {selectedWeek
                              ? `Week ${selectedWeek} Daily Cash Breakdown`
                              : "Daily Projected Cash Breakdown (All 42 Days)"}
                          </p>
                          {selectedWeek && (
                            <button
                              type="button"
                              onClick={() => setSelectedWeek(null)}
                              className="text-[11px] text-blue-700 hover:underline cursor-pointer"
                            >
                              Show all 6 weeks
                            </button>
                          )}
                        </div>
                        <div className="overflow-x-auto max-h-64 rounded-xl border border-slate-200">
                          <table className="w-full text-left text-xs">
                            <thead className="bg-slate-50 text-slate-600 sticky top-0">
                              <tr>
                                <th className="px-2.5 py-2 font-medium">Date</th>
                                <th className="px-2.5 py-2 font-medium text-right">P10</th>
                                <th className="px-2.5 py-2 font-medium text-right">P50</th>
                                <th className="px-2.5 py-2 font-medium text-right">Risk</th>
                                <th className="px-2.5 py-2 font-medium">Scheduled Events</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {filteredDailyRows.map((pt) => (
                                <tr key={pt.day_index}>
                                  <td className="px-2.5 py-1.5 whitespace-nowrap text-slate-600">
                                    {pt.date}
                                  </td>
                                  <td className="px-2.5 py-1.5 text-right whitespace-nowrap text-slate-600">
                                    {formatCAD(pt.p10)}
                                  </td>
                                  <td
                                    className={cn(
                                      "px-2.5 py-1.5 text-right whitespace-nowrap font-semibold",
                                      pt.p50 < 0 ? "text-rose-700" : "text-slate-900"
                                    )}
                                  >
                                    {formatCAD(pt.p50)}
                                  </td>
                                  <td className="px-2.5 py-1.5 text-right whitespace-nowrap text-slate-600">
                                    {formatPercent(pt.shortfall_probability)}
                                  </td>
                                  <td className="px-2.5 py-1.5 text-[11px] text-slate-600">
                                    {pt.key_events.join("; ") || "—"}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    </div>

                    <p className="text-[11px] text-slate-500 border-t border-slate-100 pt-3">
                      {forecast.summary.model_assumptions_note}
                    </p>
                  </CardContent>
                )}
              </Card>
            </div>

            {/* Right Rail: Contextual AI Copilot */}
            <aside className="xl:col-span-4 space-y-4">
              <CopilotPanel
                response={copilotResp}
                isLoading={loadingCopilot}
                pendingClarification={pendingClarification?.priorQuestion || null}
                onClearClarification={() => setPendingClarification(null)}
                onAsk={handleAskCopilot}
                onApplyScenarios={(suggested) => {
                  const combined = [...scenarios, ...suggested];
                  runScenariosUpdate(combined);
                  setActiveTab("simulator");
                }}
              />
            </aside>
          </div>
        )}

        {activeTab === "simulator" && forecast && (
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
            <div className="xl:col-span-8">
              <WhatIfSimulator
                asOfDate={forecast.as_of_date}
                openInvoices={forecast.open_invoices}
                biggestClientName={forecast.biggest_client_name}
                scenarios={scenarios}
                comparison={comparison}
                isLoading={loadingSim}
                minimumReserve={assumptions.minimum_reserve}
                onAddScenario={(sc) => runScenariosUpdate([...scenarios, sc])}
                onRemoveScenario={(idx) =>
                  runScenariosUpdate(scenarios.filter((_, i) => i !== idx))
                }
                onReset={() => runScenariosUpdate([])}
                onAskNaturalLanguage={handleNaturalLanguageSimulate}
              />
            </div>
            <aside className="xl:col-span-4">
              <CopilotPanel
                response={copilotResp}
                isLoading={loadingCopilot}
                pendingClarification={pendingClarification?.priorQuestion || null}
                onClearClarification={() => setPendingClarification(null)}
                onAsk={handleAskCopilot}
                onApplyScenarios={(suggested) =>
                  runScenariosUpdate([...scenarios, ...suggested])
                }
              />
            </aside>
          </div>
        )}

        {activeTab === "data" && (
          <DataManagement
            businesses={businesses}
            selectedBusinessId={selectedBusinessId}
            overview={overview}
            assumptions={assumptions}
            sessionId={sessionId}
            backtest={backtest}
            onSelectBusiness={handleSelectBusiness}
            onUpdateAssumptions={(next) => setAssumptions(next)}
            onDataApplied={() =>
              refreshAll(selectedBusinessId, assumptions, scenarios)
            }
            onResetSession={handleResetSession}
          />
        )}
      </main>

      <QuickStartModal
        open={quickStartOpen}
        asOfDate={forecast?.as_of_date || "2026-11-25"}
        biggestClientName={forecast?.biggest_client_name}
        onClose={() => setQuickStartOpen(false)}
        onRunPresetScenario={(spec) => {
          setActiveTab("simulator");
          runScenariosUpdate([spec]);
        }}
        onResetDemo={handleResetSession}
      />
    </div>
  );
}

export default App;
