from __future__ import annotations

import os
import re
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from backend.api.schemas import (
    BusinessDataset,
    BusinessProfile,
    CSVUploadPreviewResponse,
    CopilotExplainRequest,
    CopilotResponse,
    ForecastAssumptions,
    ForecastRequest,
    ForecastResult,
    ScenarioComparisonResult,
    SimulateRequest,
)
from backend.api.store import DemoStore, TEMPLATES_DIR, export_synthetic_artifacts
from backend.ai.copilot import generate_copilot_response
from backend.forecasting.backtest import backtest_holdout
from backend.forecasting.engine import run_forecast
from backend.ingestion.csv_loader import infer_recurring_from_transactions, parse_and_validate_csv
from backend.scenarios.engine import apply_scenarios_and_compare

load_dotenv()

IS_PRODUCTION = os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB
SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{12,64}$")
BUSINESS_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class _SlidingWindowLimiter:
    """In-memory per-IP sliding-window rate limiter to protect public endpoints and AI spend."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please wait a moment before trying again.",
                )
            q.append(now)


rate_limiter = _SlidingWindowLimiter()

app = FastAPI(
    title="CashCast AI API",
    description="Six-week cash weather forecasting, Monte Carlo what-if simulation, and grounded AI copilot.",
    version="1.0.0",
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)


@app.exception_handler(Exception)
async def _unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    # Never expose stack traces, paths, or internal secrets in unhandled error responses
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
    )


raw_origins = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if o.strip()
]
if IS_PRODUCTION:
    cors_origins = [o for o in raw_origins if o != "*"]
else:
    cors_origins = raw_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)

store = DemoStore()
if not (TEMPLATES_DIR / "transactions_template.csv").exists():
    export_synthetic_artifacts()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _validate_session_id(session_id: Optional[str]) -> Optional[str]:
    if session_id is None:
        return None
    if not SESSION_ID_RE.match(session_id):
        raise HTTPException(
            status_code=422,
            detail="Invalid session_id format (must be 12-64 alphanumeric, '-' or '_' characters).",
        )
    return session_id


def _validate_business_id(business_id: str) -> str:
    if not BUSINESS_ID_RE.match(business_id):
        raise HTTPException(status_code=422, detail="Invalid business_id format.")
    return business_id


def _get_dataset_or_404(business_id: str, session_id: Optional[str] = None) -> BusinessDataset:
    _validate_business_id(business_id)
    _validate_session_id(session_id)
    try:
        return store.get_business(business_id, session_id=session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Business profile not found.") from exc


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/businesses", response_model=list[BusinessProfile])
def list_businesses() -> list[BusinessProfile]:
    return store.list_profiles()


@app.get("/api/businesses/{business_id}")
def get_business_overview(
    business_id: str,
    session_id: Optional[str] = Query(default=None),
) -> dict:
    ds = _get_dataset_or_404(business_id, session_id=session_id)
    recent_txs = sorted(ds.transactions, key=lambda t: t.date, reverse=True)[:30]
    return {
        "profile": ds.profile.model_dump(mode="json"),
        "transaction_count": len(ds.transactions),
        "invoice_count": len(ds.invoices),
        "recent_transactions": [t.model_dump(mode="json") for t in recent_txs],
        "invoices": [
            i.model_dump(mode="json")
            for i in sorted(ds.invoices, key=lambda x: x.due_date, reverse=True)[:25]
        ],
        "recurring_items": [r.model_dump(mode="json") for r in ds.recurring_items],
    }


@app.post("/api/forecast", response_model=ForecastResult)
def create_forecast(req: ForecastRequest, request: Request) -> ForecastResult:
    rate_limiter.check(f"compute:{_client_ip(request)}", max_requests=60, window_seconds=60)
    ds = _get_dataset_or_404(req.business_id, session_id=req.session_id)
    assumptions = req.assumptions or ForecastAssumptions(
        minimum_reserve=ds.profile.default_minimum_reserve
    )
    return run_forecast(ds, assumptions=assumptions)


@app.post("/api/simulate", response_model=ScenarioComparisonResult)
def simulate_scenarios(req: SimulateRequest, request: Request) -> ScenarioComparisonResult:
    rate_limiter.check(f"compute:{_client_ip(request)}", max_requests=60, window_seconds=60)
    ds = _get_dataset_or_404(req.business_id, session_id=req.session_id)
    assumptions = req.assumptions or ForecastAssumptions(
        minimum_reserve=ds.profile.default_minimum_reserve
    )
    return apply_scenarios_and_compare(ds, scenarios=req.scenarios, assumptions=assumptions)


@app.post("/api/copilot", response_model=CopilotResponse)
def ask_copilot(req: CopilotExplainRequest, request: Request) -> CopilotResponse:
    ip = _client_ip(request)
    rate_limiter.check(f"copilot_min:{ip}", max_requests=25, window_seconds=60)
    rate_limiter.check(f"copilot_hr:{ip}", max_requests=120, window_seconds=3600)
    ds = _get_dataset_or_404(req.business_id, session_id=req.session_id)
    assumptions = req.assumptions or ForecastAssumptions(
        minimum_reserve=ds.profile.default_minimum_reserve
    )
    if req.scenarios:
        comp = apply_scenarios_and_compare(ds, scenarios=req.scenarios, assumptions=assumptions)
        return generate_copilot_response(
            forecast=comp.baseline,
            comparison=comp,
            question=req.question,
            prior_question=req.prior_question,
            pending_clarification=req.pending_clarification,
        )
    forecast = run_forecast(ds, assumptions=assumptions)
    return generate_copilot_response(
        forecast=forecast,
        comparison=None,
        question=req.question,
        prior_question=req.prior_question,
        pending_clarification=req.pending_clarification,
    )


@app.get("/api/templates/{dataset_type}")
def download_template(dataset_type: Literal["transactions", "invoices"]) -> FileResponse:
    filename = (
        "transactions_template.csv"
        if dataset_type == "transactions"
        else "invoices_template.csv"
    )
    path = TEMPLATES_DIR / filename
    if not path.exists():
        export_synthetic_artifacts()
    return FileResponse(path, media_type="text/csv", filename=filename)


@app.post("/api/upload-csv", response_model=CSVUploadPreviewResponse)
async def upload_csv(
    request: Request,
    file: UploadFile = File(...),
    dataset_type: Literal["transactions", "invoices"] = Form(...),
    business_id: str = Form("agency"),
    session_id: str = Form(...),
    apply: bool = Form(False),
    merge_mode: Literal["append", "replace"] = Form("append"),
    recurring_strategy: Literal["infer", "keep_existing", "clear"] = Form("infer"),
    confirm_replace_recurring: bool = Form(False),
) -> CSVUploadPreviewResponse:
    rate_limiter.check(f"upload:{_client_ip(request)}", max_requests=15, window_seconds=60)
    base_ds = _get_dataset_or_404(business_id, session_id=session_id)

    raw_bytes = await file.read(MAX_CSV_BYTES + 1)
    if len(raw_bytes) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=413,
            detail="CSV upload exceeds maximum 2 MB file size limit.",
        )

    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        csv_text = raw_bytes.decode("latin-1")

    validation_target = base_ds
    if merge_mode == "replace":
        validation_target = base_ds.model_copy(
            update={
                "transactions": [] if dataset_type == "transactions" else base_ds.transactions,
                "invoices": [] if dataset_type == "invoices" else base_ds.invoices,
            }
        )

    preview, parsed_items = parse_and_validate_csv(
        csv_text=csv_text,
        dataset_type=dataset_type,
        base_dataset=validation_target,
        session_id=session_id,
    )

    inferred_recurring = []
    if dataset_type == "transactions" and merge_mode == "replace" and parsed_items:
        max_tx_dt = max((t.date for t in parsed_items), default=base_ds.profile.as_of_date)
        effective_as_of = max(base_ds.profile.as_of_date, max_tx_dt)
        inferred_recurring = infer_recurring_from_transactions(parsed_items, effective_as_of)  # type: ignore[arg-type]
        preview.inferred_recurring_count = len(inferred_recurring)
        preview.inferred_recurring_summary = [
            f"{r.name} ({'-' if r.direction == 'outflow' else '+'}${r.amount:,.0f} {r.cadence}, next {r.next_date.isoformat()})"
            for r in inferred_recurring
        ]
        if inferred_recurring:
            preview.warnings.append(
                f"Replace mode detected {len(inferred_recurring)} recurring item(s) in your CSV. "
                "Confirm how future recurring obligations should be handled before applying."
            )
        else:
            preview.warnings.append(
                "Replace mode warning: no recurring obligations (e.g., payroll, rent, taxes) were detected in this CSV. "
                "Existing demo recurring schedules will be cleared unless you choose 'keep_existing'."
            )

    if apply and not preview.errors and parsed_items:
        if dataset_type == "transactions" and merge_mode == "replace" and not confirm_replace_recurring:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Replacing transactions affects future recurring obligations. "
                    "Please confirm recurring obligation handling (confirm_replace_recurring=true)."
                ),
            )

        updated_ds = base_ds.model_copy(deep=True)
        if dataset_type == "transactions":
            if merge_mode == "replace":
                updated_ds.transactions = parsed_items  # type: ignore[assignment]
                if recurring_strategy == "infer":
                    updated_ds.recurring_items = inferred_recurring
                elif recurring_strategy == "clear":
                    updated_ds.recurring_items = []
            else:
                updated_ds.transactions.extend(parsed_items)  # type: ignore[arg-type]
        else:
            if merge_mode == "replace":
                updated_ds.invoices = parsed_items  # type: ignore[assignment]
            else:
                updated_ds.invoices.extend(parsed_items)  # type: ignore[arg-type]

        max_tx_dt = max((t.date for t in updated_ds.transactions), default=updated_ds.profile.as_of_date)
        if max_tx_dt > updated_ds.profile.as_of_date:
            updated_ds.profile.as_of_date = max_tx_dt

        updated_ds.profile.is_synthetic = merge_mode != "replace"
        updated_ds.profile.data_source_label = (
            "Session CSV Upload (Ephemeral, Not Persisted)"
            if merge_mode == "replace"
            else "Demo + Session CSV Upload (Ephemeral)"
        )
        store.save_session_dataset(session_id, business_id, updated_ds)
        preview.applied = True

    return preview


@app.delete("/api/session/{session_id}")
def reset_session_data(
    session_id: str,
    business_id: Optional[str] = Query(default=None),
) -> dict[str, str]:
    _validate_session_id(session_id)
    if business_id is not None:
        _validate_business_id(business_id)
    store.clear_session_dataset(session_id=session_id, business_id=business_id)
    return {"status": "cleared"}


@app.get("/api/backtest/{business_id}")
def get_backtest_metrics(business_id: str, request: Request) -> dict:
    rate_limiter.check(f"compute:{_client_ip(request)}", max_requests=60, window_seconds=60)
    ds = _get_dataset_or_404(business_id)
    return backtest_holdout(ds)
