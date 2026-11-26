import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  RefreshCw,
  RotateCcw,
  Upload,
} from "lucide-react";
import type {
  BacktestMetrics,
  BusinessOverview,
  BusinessProfile,
  CSVUploadPreviewResponse,
  ForecastAssumptions,
  RiskTolerance,
} from "../types/cashcast";
import { api } from "../lib/api";
import { formatCAD } from "../lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "./ui/primitives";

interface DataManagementProps {
  businesses: BusinessProfile[];
  selectedBusinessId: string;
  overview: BusinessOverview | null;
  assumptions: ForecastAssumptions;
  sessionId: string;
  backtest: BacktestMetrics | null;
  onSelectBusiness: (id: string) => void;
  onUpdateAssumptions: (next: ForecastAssumptions) => void;
  onDataApplied: () => void;
  onResetSession: () => void;
}

export function DataManagement({
  businesses,
  selectedBusinessId,
  overview,
  assumptions,
  sessionId,
  backtest,
  onSelectBusiness,
  onUpdateAssumptions,
  onDataApplied,
  onResetSession,
}: DataManagementProps) {
  const [reserveInput, setReserveInput] = useState<string>(
    String(assumptions.minimum_reserve)
  );
  const [tolerance, setTolerance] = useState<RiskTolerance>(
    assumptions.risk_tolerance
  );
  const [simCount, setSimCount] = useState<string>(
    String(assumptions.num_simulations)
  );

  const [datasetType, setDatasetType] = useState<"transactions" | "invoices">(
    "transactions"
  );
  const [mergeMode, setMergeMode] = useState<"append" | "replace">("append");
  const [recurringStrategy, setRecurringStrategy] = useState<
    "infer" | "keep_existing" | "clear"
  >("infer");
  const [confirmReplaceRecurring, setConfirmReplaceRecurring] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CSVUploadPreviewResponse | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSaveAssumptions = (e: React.FormEvent) => {
    e.preventDefault();
    onUpdateAssumptions({
      ...assumptions,
      minimum_reserve: Math.max(0, Number(reserveInput) || 0),
      risk_tolerance: tolerance,
      num_simulations: Math.max(1000, Number(simCount) || 1000),
    });
  };

  const handlePreviewCsv = async (applyFlag: boolean) => {
    if (!selectedFile) return;
    setBusy(true);
    setUploadError(null);
    try {
      const res = await api.uploadCsv({
        file: selectedFile,
        datasetType,
        businessId: selectedBusinessId,
        sessionId,
        apply: applyFlag,
        mergeMode,
        recurringStrategy,
        confirmReplaceRecurring,
      });
      setPreview(res);
      if (applyFlag && res.applied) {
        onDataApplied();
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "CSV upload failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Demo Businesses & Forecast Assumptions */}
        <div className="lg:col-span-6 space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Synthetic Demonstration Businesses</CardTitle>
              <p className="text-xs text-slate-500 mt-1">
                All preloaded datasets are synthetic CAD demonstration profiles with 12+ months of transactions.
              </p>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {businesses.map((b) => {
                const active = b.id === selectedBusinessId;
                return (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() => onSelectBusiness(b.id)}
                    className={`w-full text-left rounded-xl border p-3.5 transition-all cursor-pointer ${
                      active
                        ? "border-blue-600 bg-blue-50/70 ring-1 ring-blue-600"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-slate-900">{b.name}</p>
                      <Badge variant={active ? "primary" : "default"}>
                        {b.industry}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-600 mt-1">{b.description}</p>
                  </button>
                );
              })}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Forecast Assumptions</CardTitle>
              <p className="text-xs text-slate-500 mt-1">
                Customize your cash buffer floor and Monte Carlo confidence settings.
              </p>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSaveAssumptions} className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <label className="text-xs text-slate-700">
                    Minimum Reserve (CAD)
                    <input
                      type="number"
                      min={0}
                      step={500}
                      value={reserveInput}
                      onChange={(e) => setReserveInput(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                    />
                  </label>
                  <label className="text-xs text-slate-700">
                    Risk Tolerance
                    <select
                      value={tolerance}
                      onChange={(e) =>
                        setTolerance(e.target.value as RiskTolerance)
                      }
                      className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white"
                    >
                      <option value="conservative">Conservative (P10)</option>
                      <option value="balanced">Balanced (P25)</option>
                      <option value="aggressive">Aggressive (P50)</option>
                    </select>
                  </label>
                  <label className="text-xs text-slate-700">
                    Monte Carlo Runs
                    <select
                      value={simCount}
                      onChange={(e) => setSimCount(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white"
                    >
                      <option value="1000">1,000 runs</option>
                      <option value="2500">2,500 runs</option>
                      <option value="5000">5,000 runs</option>
                    </select>
                  </label>
                </div>
                <Button type="submit" variant="primary" size="sm">
                  <RefreshCw className="h-3.5 w-3.5" />
                  Recalculate Forecast
                </Button>
              </form>
            </CardContent>
          </Card>

          {backtest && (
            <Card>
              <CardHeader>
                <CardTitle>Historical Holdout Benchmark (Last 42 Days)</CardTitle>
                <p className="text-xs text-slate-500 mt-1">
                  Point-in-time backtest comparing CashCast P50 against a naive historical daily-average baseline.
                </p>
              </CardHeader>
              <CardContent className="grid grid-cols-3 gap-3 text-xs">
                <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                  <p className="text-slate-500">CashCast P50 MAE</p>
                  <p className="text-base font-bold text-slate-900 mt-0.5">
                    {formatCAD(backtest.mc_p50_mae_cad)}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                  <p className="text-slate-500">Naive Baseline MAE</p>
                  <p className="text-base font-bold text-slate-900 mt-0.5">
                    {formatCAD(backtest.naive_mae_cad)}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                  <p className="text-slate-500">P10–P90 Coverage</p>
                  <p className="text-base font-bold text-slate-900 mt-0.5">
                    {backtest.p10_p90_coverage_pct}%
                  </p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>

        {/* CSV Upload & Preview */}
        <div className="lg:col-span-6 space-y-6">
          <Card>
            <CardHeader className="flex flex-row items-start justify-between gap-2">
              <div>
                <CardTitle>Upload CSV Data (Session-Only)</CardTitle>
                <p className="text-xs text-slate-500 mt-1">
                  Uploaded files are validated, deduplicated, and kept strictly in your active browser session (not persisted to disk).
                </p>
              </div>
              <Button type="button" variant="ghost" size="sm" onClick={onResetSession}>
                <RotateCcw className="h-3.5 w-3.5" />
                Reset Session
              </Button>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <a
                  href={api.templateUrl("transactions")}
                  download="transactions_template.csv"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  Transactions Template CSV
                </a>
                <a
                  href={api.templateUrl("invoices")}
                  download="invoices_template.csv"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  Invoices Template CSV
                </a>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <label className="text-xs text-slate-700">
                  CSV Type
                  <select
                    value={datasetType}
                    onChange={(e) => {
                      setDatasetType(e.target.value as "transactions" | "invoices");
                      setPreview(null);
                    }}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white"
                  >
                    <option value="transactions">Transactions</option>
                    <option value="invoices">Invoices</option>
                  </select>
                </label>
                <label className="text-xs text-slate-700">
                  Import Mode
                  <select
                    value={mergeMode}
                    onChange={(e) => {
                      setMergeMode(e.target.value as "append" | "replace");
                      setConfirmReplaceRecurring(false);
                      setPreview(null);
                    }}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white"
                  >
                    <option value="append">Append to active business</option>
                    <option value="replace">Replace active records</option>
                  </select>
                </label>
              </div>

              {datasetType === "transactions" && mergeMode === "replace" && (
                <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 space-y-2.5 text-xs text-amber-950">
                  <p className="font-semibold flex items-center gap-1.5">
                    <AlertTriangle className="h-4 w-4 text-amber-700 shrink-0" />
                    Future Recurring Obligations Handling
                  </p>
                  <label className="block text-amber-900">
                    When replacing transactions, how should future recurring bills/income (payroll, rent, taxes) be handled?
                    <select
                      value={recurringStrategy}
                      onChange={(e) =>
                        setRecurringStrategy(
                          e.target.value as "infer" | "keep_existing" | "clear"
                        )
                      }
                      className="mt-1.5 w-full rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
                    >
                      <option value="infer">
                        Infer recurring schedules from uploaded CSV (Recommended)
                      </option>
                      <option value="keep_existing">
                        Keep existing demo recurring obligations
                      </option>
                      <option value="clear">
                        Clear all future recurring obligations
                      </option>
                    </select>
                  </label>
                  <label className="flex items-start gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={confirmReplaceRecurring}
                      onChange={(e) => setConfirmReplaceRecurring(e.target.checked)}
                      className="mt-0.5 rounded border-amber-400"
                    />
                    <span>
                      I confirm replacing transactions and the selected recurring obligation rule above.
                    </span>
                  </label>
                </div>
              )}

              <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/70 p-5 cursor-pointer hover:bg-slate-100/70 transition-colors">
                <FileSpreadsheet className="h-7 w-7 text-slate-500 mb-2" />
                <span className="text-xs font-medium text-slate-700">
                  {selectedFile ? selectedFile.name : "Choose a .csv file to validate & preview"}
                </span>
                <input
                  type="file"
                  accept=".csv,text/csv"
                  className="hidden"
                  onChange={(e) => {
                    setSelectedFile(e.target.files?.[0] || null);
                    setPreview(null);
                    setUploadError(null);
                  }}
                />
              </label>

              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!selectedFile || busy}
                  onClick={() => handlePreviewCsv(false)}
                >
                  Validate & Preview
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={
                    !selectedFile ||
                    busy ||
                    (datasetType === "transactions" &&
                      mergeMode === "replace" &&
                      !confirmReplaceRecurring) ||
                    (preview !== null && (preview.errors.length > 0 || preview.valid_rows === 0))
                  }
                  onClick={() => handlePreviewCsv(true)}
                >
                  <Upload className="h-3.5 w-3.5" />
                  Apply to Active Forecast
                </Button>
              </div>

              {uploadError && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                  {uploadError}
                </div>
              )}

              {preview && (
                <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <Badge variant="default">Total: {preview.total_rows}</Badge>
                    <Badge variant="success">Valid: {preview.valid_rows}</Badge>
                    <Badge variant="cloudy">
                      Duplicates skipped: {preview.duplicate_rows}
                    </Badge>
                    {preview.applied && (
                      <Badge variant="primary">
                        <CheckCircle2 className="h-3 w-3" />
                        Applied to Session
                      </Badge>
                    )}
                  </div>

                  {preview.errors.length > 0 && (
                    <div className="rounded-lg border border-rose-200 bg-rose-50 p-2.5 space-y-1">
                      <p className="text-xs font-semibold text-rose-900 flex items-center gap-1">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        Validation Errors ({preview.errors.length})
                      </p>
                      {preview.errors.slice(0, 6).map((err, i) => (
                        <p key={i} className="text-[11px] text-rose-800">
                          Row {err.row_number} ({err.field}): {err.message}
                        </p>
                      ))}
                    </div>
                  )}

                  {preview.inferred_recurring_summary.length > 0 && (
                    <div className="text-[11px] text-blue-900 bg-blue-50 border border-blue-200 rounded-lg p-2.5 space-y-1">
                      <p className="font-semibold">
                        Inferred Recurring Schedules ({preview.inferred_recurring_count}):
                      </p>
                      {preview.inferred_recurring_summary.map((item, i) => (
                        <p key={i}>• {item}</p>
                      ))}
                    </div>
                  )}

                  {preview.warnings.length > 0 && (
                    <div className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-2.5 space-y-0.5">
                      {preview.warnings.slice(0, 4).map((w, i) => (
                        <p key={i}>{w}</p>
                      ))}
                    </div>
                  )}

                  {preview.preview_rows.length > 0 && (
                    <div className="overflow-x-auto max-h-44 rounded-lg border border-slate-200 bg-white">
                      <table className="w-full text-left text-[11px]">
                        <thead className="bg-slate-100 text-slate-600">
                          <tr>
                            {Object.keys(preview.preview_rows[0])
                              .slice(0, 5)
                              .map((k) => (
                                <th key={k} className="px-2.5 py-1.5 font-medium">
                                  {k}
                                </th>
                              ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {preview.preview_rows.slice(0, 5).map((row, idx) => (
                            <tr key={idx}>
                              {Object.values(row)
                                .slice(0, 5)
                                .map((val, j) => (
                                  <td key={j} className="px-2.5 py-1.5 text-slate-700">
                                    {String(val ?? "")}
                                  </td>
                                ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Active Data Snapshot Preview */}
          {overview && (
            <Card>
              <CardHeader>
                <CardTitle>Active Dataset Preview</CardTitle>
                <p className="text-xs text-slate-500 mt-0.5">
                  {overview.transaction_count} transactions · {overview.invoice_count} invoices · Source: {overview.profile.data_source_label}
                </p>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto max-h-56 rounded-xl border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-slate-600">
                      <tr>
                        <th className="px-3 py-2 font-medium">Date</th>
                        <th className="px-3 py-2 font-medium">Description</th>
                        <th className="px-3 py-2 font-medium text-right">Amount (CAD)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {overview.recent_transactions.slice(0, 8).map((tx) => (
                        <tr key={tx.id}>
                          <td className="px-3 py-2 text-slate-500 whitespace-nowrap">
                            {tx.date}
                          </td>
                          <td className="px-3 py-2 text-slate-800">{tx.description}</td>
                          <td
                            className={`px-3 py-2 text-right font-medium whitespace-nowrap ${
                              tx.amount >= 0 ? "text-emerald-700" : "text-slate-800"
                            }`}
                          >
                            {formatCAD(tx.amount, true)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
