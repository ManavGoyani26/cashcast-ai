import { useState } from "react";
import { AlertCircle, Bot, Play, Send, ShieldCheck, X } from "lucide-react";
import type { CopilotResponse, ScenarioSpec } from "../types/cashcast";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "./ui/primitives";

interface CopilotPanelProps {
  response: CopilotResponse | null;
  isLoading: boolean;
  pendingClarification?: string | null;
  onClearClarification?: () => void;
  onAsk: (question: string, isQuickSuggest?: boolean) => Promise<void>;
  onApplyScenarios: (scenarios: ScenarioSpec[]) => void;
}

const SUGGESTED_QUESTIONS = [
  "Why does Week 4 look risky?",
  "Can I afford to hire another employee?",
  "What happens if my biggest client leaves?",
  "What if my client pays three weeks late?",
  "How much can I spend on equipment?",
  "What can I do to improve my cash position?",
];

export function CopilotPanel({
  response,
  isLoading,
  pendingClarification,
  onClearClarification,
  onAsk,
  onApplyScenarios,
}: CopilotPanelProps) {
  const [question, setQuestion] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim() || isLoading) return;
    const q = question.trim();
    setQuestion("");
    await onAsk(q);
  };

  return (
    <Card className="border-slate-200 bg-white">
      <CardHeader className="pb-3 border-b border-slate-100">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <div className="rounded-xl bg-blue-50 p-2 text-blue-700">
              <Bot className="h-4 w-4" />
            </div>
            <div>
              <CardTitle className="text-sm">AI Financial Copilot</CardTitle>
              <p className="text-[11px] text-slate-500">
                Explains verified engine figures & translates questions into scenarios
              </p>
            </div>
          </div>
          {response && (
            <Badge variant={response.mode === "gemini" ? "primary" : "default"}>
              {response.mode === "gemini" ? "Gemini Structured" : "Rule-Based Fallback"}
            </Badge>
          )}
        </div>
      </CardHeader>

      <CardContent className="p-4 space-y-4">
        {/* Suggested quick questions */}
        <div className="flex flex-wrap gap-1.5">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => onAsk(q, true)}
              disabled={isLoading}
              className="rounded-full border border-slate-200 bg-slate-50 hover:bg-blue-50 hover:border-blue-200 px-2.5 py-1 text-[11px] text-slate-700 transition-colors cursor-pointer disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>

        {/* Response Output */}
        {isLoading ? (
          <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 text-xs text-slate-600 animate-pulse">
            Analyzing your 42-day cash forecast...
          </div>
        ) : response ? (
          <div className="space-y-3">
            {response.needs_clarification && response.clarification_question && (
              <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-amber-700" />
                <div>
                  <p className="font-semibold">Missing Scenario Parameter</p>
                  <p className="mt-0.5">{response.clarification_question}</p>
                </div>
              </div>
            )}

            <div className="rounded-xl bg-slate-50 border border-slate-200/80 p-3.5 text-sm leading-relaxed text-slate-800">
              {response.answer}
            </div>

            {response.suggested_scenarios.length > 0 && (
              <div className="flex items-center justify-between gap-2 rounded-xl border border-blue-200 bg-blue-50/70 p-3">
                <div className="text-xs text-blue-950">
                  <span className="font-semibold">Detected Scenario: </span>
                  {response.suggested_scenarios
                    .map((s) => s.label || s.type)
                    .join(", ")}
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  onClick={() => onApplyScenarios(response.suggested_scenarios)}
                >
                  <Play className="h-3 w-3" />
                  Run in Simulator
                </Button>
              </div>
            )}

            {response.key_drivers.length > 0 && (
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                  Key Forecast Drivers
                </p>
                <ul className="space-y-1">
                  {response.key_drivers.map((d, i) => (
                    <li key={i} className="text-xs text-slate-700 flex items-start gap-1.5">
                      <span className="text-blue-600 font-bold">•</span>
                      <span>{d}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="flex items-start gap-1.5 pt-2 border-t border-slate-100 text-[11px] text-slate-500">
              <ShieldCheck className="h-3.5 w-3.5 shrink-0 mt-0.5 text-slate-400" />
              <span>{response.disclaimer}</span>
            </div>
          </div>
        ) : null}

        {/* Multi-turn clarification follow-up indicator */}
        {pendingClarification && (
          <div className="flex items-center justify-between gap-2 rounded-lg bg-amber-50/80 border border-amber-200 px-2.5 py-1.5 text-[11px] text-amber-900">
            <span className="truncate">
              Follow-up for: <span className="font-medium">{pendingClarification}</span>
            </span>
            {onClearClarification && (
              <button
                type="button"
                onClick={onClearClarification}
                aria-label="Cancel follow-up"
                className="rounded p-0.5 hover:bg-amber-200/70 cursor-pointer"
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </div>
        )}

        {/* Question Form */}
        <form onSubmit={handleSubmit} className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={
              pendingClarification
                ? "Enter missing details (e.g. $2,800 biweekly)..."
                : "Ask about a risk week, hiring, invoice delay..."
            }
            className="flex-1 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
          />
          <Button type="submit" size="sm" variant="default" disabled={isLoading || !question.trim()}>
            <Send className="h-3.5 w-3.5" />
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
