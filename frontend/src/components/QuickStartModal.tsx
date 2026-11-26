import { HelpCircle, Play, RotateCcw, X } from "lucide-react";
import type { ScenarioSpec } from "../types/cashcast";
import { Button, Card, CardContent, CardHeader, CardTitle } from "./ui/primitives";

interface QuickStartModalProps {
  open: boolean;
  asOfDate: string;
  biggestClientName?: string | null;
  onClose: () => void;
  onRunPresetScenario: (scenario: ScenarioSpec) => void;
  onResetDemo: () => void;
}

function addDaysIso(iso: string, days: number): string {
  const dt = new Date(`${iso}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + days);
  return dt.toISOString().slice(0, 10);
}

export function QuickStartModal({
  open,
  asOfDate,
  biggestClientName,
  onClose,
  onRunPresetScenario,
  onResetDemo,
}: QuickStartModalProps) {
  if (!open) return null;

  const recommended: { title: string; detail: string; spec: ScenarioSpec }[] = [
    {
      title: "1. Hire an employee at $2,800 biweekly",
      detail: "Tests recurring payroll expansion starting in 7 days.",
      spec: {
        type: "hire_employee",
        label: "Hire ($2,800/biweekly)",
        amount: 2800,
        cadence: "biweekly",
        start_date: addDaysIso(asOfDate, 7),
      },
    },
    {
      title: `2. Lose largest client (${biggestClientName || "top client"})`,
      detail: "Removes future unbilled revenue while preserving open collectible invoices.",
      spec: {
        type: "lose_biggest_client",
        label: `Lose ${biggestClientName || "Biggest Client"}`,
        client_name: biggestClientName || undefined,
        start_date: addDaysIso(asOfDate, 1),
      },
    },
    {
      title: "3. Delay an outstanding invoice by 14 days",
      detail: "Shifts your largest open invoice two weeks later to test timing risk.",
      spec: {
        type: "delay_invoice",
        label: "Delay Invoice +14d",
        delay_days: 14,
      },
    },
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="quickstart-title"
    >
      <Card className="w-full max-w-2xl max-h-[90vh] overflow-y-auto shadow-xl">
        <CardHeader className="flex flex-row items-start justify-between gap-4 border-b border-slate-100">
          <div className="flex items-center gap-2">
            <HelpCircle className="h-5 w-5 text-blue-700 shrink-0" />
            <div>
              <CardTitle id="quickstart-title">CashCast AI — Reviewer Quick Start</CardTitle>
              <p className="text-xs text-slate-500 mt-0.5">
                All preloaded businesses use synthetic CAD demonstration data. No login or API key required.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Quick Start"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </CardHeader>

        <CardContent className="p-5 space-y-5 text-xs text-slate-700 leading-relaxed">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="font-semibold text-slate-900">1. Select a Demo Business</p>
              <p className="mt-1">
                Use the top dropdown to switch between a marketing agency, an independent contractor, and a neighbourhood restaurant (13 months of CAD history each).
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="font-semibold text-slate-900">2. Read Cash Weather Cards</p>
              <p className="mt-1">
                Each weekly card reflects the probability of a negative cash balance on <strong>any day</strong> that week (Sunny &lt;5% to Stormy ≥50%, conditional on the model).
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="font-semibold text-slate-900">3. Safe-to-Spend & Limits</p>
              <p className="mt-1">
                Estimates how much cash sits above your configurable minimum reserve at your chosen risk tolerance across the 42-day horizon. Not guaranteed financial advice.
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="font-semibold text-slate-900">4. AI Copilot & Demo Reset</p>
              <p className="mt-1">
                Ask questions in the Copilot panel (runs deterministically via Rule-Based Fallback unless a server-side Gemini key is enabled). Use <strong>Reset Demo</strong> anytime to restore defaults.
              </p>
            </div>
          </div>

          <div className="space-y-2.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Try Recommended What-If Scenarios (1-Click)
            </p>
            {recommended.map((item) => (
              <div
                key={item.title}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-xl border border-blue-200/80 bg-blue-50/40 p-3"
              >
                <div>
                  <p className="font-semibold text-slate-900">{item.title}</p>
                  <p className="text-[11px] text-slate-600">{item.detail}</p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  onClick={() => {
                    onRunPresetScenario(item.spec);
                    onClose();
                  }}
                >
                  <Play className="h-3 w-3" />
                  Simulate
                </Button>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-slate-100">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                onResetDemo();
                onClose();
              }}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Demo to Default State
            </Button>
            <Button type="button" size="sm" variant="default" onClick={onClose}>
              Done
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
