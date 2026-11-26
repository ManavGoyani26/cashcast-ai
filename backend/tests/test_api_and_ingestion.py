from __future__ import annotations

from datetime import date, timedelta
from fastapi.testclient import TestClient

from backend.ai.copilot import generate_copilot_response
from backend.api.main import app
from backend.api.store import DemoStore
from backend.forecasting.engine import run_forecast
from backend.ingestion.csv_loader import parse_and_validate_csv

client = TestClient(app)


def test_invalid_csv_uploads():
    store = DemoStore()
    ds = store.get_business("agency")

    # Missing required columns
    bad_header_csv = "foo,bar\n1,2\n"
    preview, items = parse_and_validate_csv(bad_header_csv, "transactions", ds, "sess-test-12345")
    assert len(preview.errors) == 1
    assert "Missing required column" in preview.errors[0].message
    assert items == []

    # Invalid date and non-numeric amount
    bad_rows_csv = (
        "date,description,amount,category\n"
        "not-a-date,Coffee,-12.50,Meals\n"
        "2026-11-20,Client Pay,abc,Income\n"
    )
    preview2, items2 = parse_and_validate_csv(bad_rows_csv, "transactions", ds, "sess-test-12345")
    assert len(preview2.errors) == 2
    assert preview2.valid_rows == 0


def test_duplicate_transactions_and_session_upload_isolation():
    store = DemoStore()
    ds = store.get_business("contractor")
    first_tx = ds.transactions[0]

    csv_content = (
        "date,description,amount,category,counterparty\n"
        f"{first_tx.date.isoformat()},{first_tx.description},{first_tx.amount},{first_tx.category},{first_tx.counterparty}\n"
        "2026-11-24,New Workshop Fee,1800.00,Consulting,NewCo\n"
        "2026-11-24,New Workshop Fee,1800.00,Consulting,NewCo\n"
    )
    res = client.post(
        "/api/upload-csv",
        files={"file": ("tx.csv", csv_content.encode("utf-8"), "text/csv")},
        data={
            "dataset_type": "transactions",
            "business_id": "contractor",
            "session_id": "sess-dup-test-0001",
            "apply": "true",
            "merge_mode": "append",
        },
    )
    assert res.status_code == 200
    body = res.json()
    # Row 1 duplicates existing dataset tx, Row 3 duplicates Row 2 -> only 1 valid row added
    assert body["valid_rows"] == 1
    assert body["duplicate_rows"] == 2
    assert body["applied"] is True

    # Verify session forecast reflects +1,800 CAD while default session does not
    f_sess = client.post(
        "/api/forecast",
        json={"business_id": "contractor", "session_id": "sess-dup-test-0001"},
    ).json()
    f_base = client.post(
        "/api/forecast",
        json={"business_id": "contractor"},
    ).json()
    assert f_sess["summary"]["current_cash_balance"] == f_base["summary"]["current_cash_balance"] + 1800.0

    # Clean up session
    client.delete("/api/session/sess-dup-test-0001")


def test_csv_replace_prevents_silent_recurring_drop():
    csv_replace = (
        "date,description,amount,category,counterparty,is_recurring,transaction_type\n"
        "2026-10-01,Office Lease,-2000.00,Rent,Landlord Inc,true,rent\n"
        "2026-11-01,Office Lease,-2000.00,Rent,Landlord Inc,true,rent\n"
        "2026-11-15,Client Fee,6000.00,Income,Acme Corp,false,income\n"
    )

    # 1. Preview warns & infers Office Lease recurring item
    prev = client.post(
        "/api/upload-csv",
        files={"file": ("rep.csv", csv_replace.encode("utf-8"), "text/csv")},
        data={
            "dataset_type": "transactions",
            "business_id": "contractor",
            "session_id": "sess-replace-0001",
            "apply": "false",
            "merge_mode": "replace",
        },
    )
    assert prev.status_code == 200
    prev_body = prev.json()
    assert prev_body["inferred_recurring_count"] == 1
    assert any("Office Lease" in s for s in prev_body["inferred_recurring_summary"])
    assert any("Replace mode" in w for w in prev_body["warnings"])

    # 2. Applying replace without confirmation is rejected (HTTP 400)
    unconfirmed = client.post(
        "/api/upload-csv",
        files={"file": ("rep.csv", csv_replace.encode("utf-8"), "text/csv")},
        data={
            "dataset_type": "transactions",
            "business_id": "contractor",
            "session_id": "sess-replace-0001",
            "apply": "true",
            "merge_mode": "replace",
            "confirm_replace_recurring": "false",
        },
    )
    assert unconfirmed.status_code == 400

    # 3. Applying replace WITH confirmation + infer preserves inferred Office Lease obligation
    confirmed = client.post(
        "/api/upload-csv",
        files={"file": ("rep.csv", csv_replace.encode("utf-8"), "text/csv")},
        data={
            "dataset_type": "transactions",
            "business_id": "contractor",
            "session_id": "sess-replace-0001",
            "apply": "true",
            "merge_mode": "replace",
            "recurring_strategy": "infer",
            "confirm_replace_recurring": "true",
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["applied"] is True

    ov = client.get("/api/businesses/contractor?session_id=sess-replace-0001").json()
    assert len(ov["recurring_items"]) == 1
    assert ov["recurring_items"][0]["name"] == "Office Lease"

    client.delete("/api/session/sess-replace-0001")


def test_multiturn_copilot_clarification_and_llm_grounding(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Turn 1: vague hiring question triggers clarification
    r1 = client.post(
        "/api/copilot",
        json={"business_id": "agency", "question": "Can I afford to hire another employee?"},
    ).json()
    assert r1["needs_clarification"] is True
    assert r1["suggested_scenarios"] == []

    # Turn 2: follow-up supplies missing salary & cadence with prior_question
    r2 = client.post(
        "/api/copilot",
        json={
            "business_id": "agency",
            "question": "$2,800 biweekly",
            "prior_question": "Can I afford to hire another employee?",
            "pending_clarification": r1["clarification_question"],
        },
    ).json()
    assert r2["needs_clarification"] is False
    assert len(r2["suggested_scenarios"]) == 1
    assert r2["suggested_scenarios"][0]["type"] == "hire_employee"
    assert r2["suggested_scenarios"][0]["amount"] == 2800.0
    assert r2["suggested_scenarios"][0]["cadence"] == "biweekly"


def test_ai_api_failure_and_missing_parameter_clarification(monkeypatch):
    store = DemoStore()
    ds = store.get_business("agency")
    forecast = run_forecast(ds)

    # 1. Missing API key triggers rule-based fallback cleanly
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = generate_copilot_response(forecast, question="Why does Week 4 look risky?")
    assert resp.mode == "rule_based_fallback"
    assert "Week 4" in resp.answer
    assert not resp.needs_clarification

    # 2. Missing scenario parameters asks for clarification instead of inventing numbers
    resp_hire = generate_copilot_response(forecast, question="Can I afford to hire another employee?")
    assert resp_hire.needs_clarification is True
    assert resp_hire.suggested_scenarios == []
    assert resp_hire.clarification_question is not None

    # 3. Complete NL scenario parses cleanly into ScenarioSpec
    resp_delay = generate_copilot_response(forecast, question="What if my client pays 3 weeks late?")
    assert resp_delay.needs_clarification is False
    assert len(resp_delay.suggested_scenarios) == 1
    assert resp_delay.suggested_scenarios[0].type == "delay_invoice"
    assert resp_delay.suggested_scenarios[0].delay_days == 21

    # 4. Invalid API key failure gracefully falls back instead of crashing
    monkeypatch.setenv("GEMINI_API_KEY", "invalid-key-for-test")
    resp_err = generate_copilot_response(forecast, question="What happens if my biggest client leaves?")
    assert resp_err.mode == "rule_based_fallback"
    assert resp_err.suggested_scenarios[0].type == "lose_biggest_client"


def test_api_endpoints_end_to_end():
    assert client.get("/health").status_code == 200
    businesses = client.get("/api/businesses").json()
    assert len(businesses) == 3

    sim_resp = client.post(
        "/api/simulate",
        json={
            "business_id": "restaurant",
            "scenarios": [
                {
                    "type": "purchase_equipment",
                    "amount": 4000,
                    "start_date": (date(2026, 11, 25) + timedelta(days=2)).isoformat(),
                }
            ],
        },
    )
    assert sim_resp.status_code == 200
    sim_data = sim_resp.json()
    assert sim_data["delta_min_balance_p50"] < 0
    assert len(sim_data["simulated"]["weekly_weather"]) == 6


def test_security_bounds_and_non_synthetic_redaction(monkeypatch):
    from backend.ai.copilot import _build_gemini_context

    # 1. Short/predictable or invalid session_id rejected
    bad_sess = client.post(
        "/api/forecast",
        json={"business_id": "agency", "session_id": "short"},
    )
    assert bad_sess.status_code == 422

    bad_sess_chars = client.get("/api/businesses/agency?session_id=../etc/passwd")
    assert bad_sess_chars.status_code == 422

    # 2. Oversized CSV (>2 MB) rejected with 413
    oversized = b"date,description,amount\n" + (b"2026-11-01,Test,100\n" * 120000)
    big_res = client.post(
        "/api/upload-csv",
        files={"file": ("big.csv", oversized, "text/csv")},
        data={
            "dataset_type": "transactions",
            "business_id": "agency",
            "session_id": "sess-security-0001",
            "apply": "false",
        },
    )
    assert big_res.status_code == 413

    # 3. Copilot prompt length bound (>500 chars) rejected
    long_q = client.post(
        "/api/copilot",
        json={"business_id": "agency", "question": "a" * 501},
    )
    assert long_q.status_code == 422

    # 4. Non-synthetic forecast redacts client names AND forces local fallback even if GEMINI_API_KEY is set
    store = DemoStore()
    ds = store.get_business("agency")
    ds.profile.is_synthetic = False
    fc = run_forecast(ds)
    ctx = _build_gemini_context(fc, None)
    assert ctx["business_name"] == "Uploaded Business Session"
    assert all(inv["client_name"].startswith("Client-") for inv in ctx["open_invoices"])
    assert "MapleLeaf" not in str(ctx)

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-never-called-for-non-synthetic")
    non_synth_resp = generate_copilot_response(fc, question="Why does Week 4 look risky?")
    assert non_synth_resp.mode == "rule_based_fallback"
