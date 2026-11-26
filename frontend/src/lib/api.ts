import type {
  BacktestMetrics,
  BusinessOverview,
  BusinessProfile,
  CopilotResponse,
  CSVUploadPreviewResponse,
  ForecastAssumptions,
  ForecastResult,
  ScenarioComparisonResult,
  ScenarioSpec,
} from "../types/cashcast";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ||
  "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `API error (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getBusinesses: () => request<BusinessProfile[]>("/api/businesses"),

  getBusinessOverview: (businessId: string, sessionId?: string) => {
    const qs = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : "";
    return request<BusinessOverview>(`/api/businesses/${businessId}${qs}`);
  },

  runForecast: (
    businessId: string,
    assumptions?: ForecastAssumptions,
    sessionId?: string
  ) =>
    request<ForecastResult>("/api/forecast", {
      method: "POST",
      body: JSON.stringify({
        business_id: businessId,
        session_id: sessionId,
        assumptions,
      }),
    }),

  simulateScenarios: (
    businessId: string,
    scenarios: ScenarioSpec[],
    assumptions?: ForecastAssumptions,
    sessionId?: string
  ) =>
    request<ScenarioComparisonResult>("/api/simulate", {
      method: "POST",
      body: JSON.stringify({
        business_id: businessId,
        session_id: sessionId,
        assumptions,
        scenarios,
      }),
    }),

  askCopilot: (params: {
    businessId: string;
    question?: string;
    priorQuestion?: string;
    pendingClarification?: string;
    scenarios?: ScenarioSpec[];
    assumptions?: ForecastAssumptions;
    sessionId?: string;
  }) =>
    request<CopilotResponse>("/api/copilot", {
      method: "POST",
      body: JSON.stringify({
        business_id: params.businessId,
        session_id: params.sessionId,
        question: params.question,
        prior_question: params.priorQuestion,
        pending_clarification: params.pendingClarification,
        scenarios: params.scenarios || [],
        assumptions: params.assumptions,
      }),
    }),

  uploadCsv: (params: {
    file: File;
    datasetType: "transactions" | "invoices";
    businessId: string;
    sessionId: string;
    apply: boolean;
    mergeMode: "append" | "replace";
    recurringStrategy?: "infer" | "keep_existing" | "clear";
    confirmReplaceRecurring?: boolean;
  }) => {
    const form = new FormData();
    form.append("file", params.file);
    form.append("dataset_type", params.datasetType);
    form.append("business_id", params.businessId);
    form.append("session_id", params.sessionId);
    form.append("apply", String(params.apply));
    form.append("merge_mode", params.mergeMode);
    if (params.recurringStrategy) {
      form.append("recurring_strategy", params.recurringStrategy);
    }
    if (params.confirmReplaceRecurring !== undefined) {
      form.append("confirm_replace_recurring", String(params.confirmReplaceRecurring));
    }
    return request<CSVUploadPreviewResponse>("/api/upload-csv", {
      method: "POST",
      body: form,
    });
  },

  resetSession: (sessionId: string, businessId?: string) => {
    const qs = businessId ? `?business_id=${encodeURIComponent(businessId)}` : "";
    return request<{ status: string }>(`/api/session/${encodeURIComponent(sessionId)}${qs}`, {
      method: "DELETE",
    });
  },

  getBacktest: (businessId: string) =>
    request<BacktestMetrics>(`/api/backtest/${businessId}`),

  templateUrl: (datasetType: "transactions" | "invoices") =>
    `${API_BASE}/api/templates/${datasetType}`,
};
