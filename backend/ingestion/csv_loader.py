from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Any, Literal

from backend.api.schemas import (
    BusinessDataset,
    CSVUploadPreviewResponse,
    CSVValidationError,
    Invoice,
    RecurringItem,
    Transaction,
)
from backend.forecasting.deterministic import add_months

REQUIRED_TX_FIELDS = {"date", "description", "amount"}
REQUIRED_INV_FIELDS = {"client_name", "issue_date", "due_date", "amount"}
MAX_CSV_ROWS = 5000


def _parse_date(val: str) -> date:
    s = val.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid date '{val}'. Use YYYY-MM-DD.")


def _parse_bool(val: str | None, default: bool = False) -> bool:
    if val is None or val.strip() == "":
        return default
    return val.strip().lower() in {"true", "1", "yes", "y"}


def parse_and_validate_csv(
    csv_text: str,
    dataset_type: Literal["transactions", "invoices"],
    base_dataset: BusinessDataset,
    session_id: str,
) -> tuple[CSVUploadPreviewResponse, list[Transaction] | list[Invoice]]:
    """Parse, validate, and deduplicate CSV rows without mutating base_dataset."""
    cleaned = csv_text.lstrip("\ufeff").strip()
    if not cleaned:
        return (
            CSVUploadPreviewResponse(
                session_id=session_id,
                dataset_type=dataset_type,
                total_rows=0,
                valid_rows=0,
                duplicate_rows=0,
                errors=[CSVValidationError(row_number=0, field="file", message="CSV file is empty.")],
                warnings=[],
                preview_rows=[],
                applied=False,
            ),
            [],
        )

    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        return (
            CSVUploadPreviewResponse(
                session_id=session_id,
                dataset_type=dataset_type,
                total_rows=0,
                valid_rows=0,
                duplicate_rows=0,
                errors=[CSVValidationError(row_number=0, field="header", message="Missing CSV header row.")],
                warnings=[],
                preview_rows=[],
                applied=False,
            ),
            [],
        )

    headers = {h.strip().lower() for h in reader.fieldnames if h}
    required = REQUIRED_TX_FIELDS if dataset_type == "transactions" else REQUIRED_INV_FIELDS
    missing_cols = sorted(required - headers)
    if missing_cols:
        return (
            CSVUploadPreviewResponse(
                session_id=session_id,
                dataset_type=dataset_type,
                total_rows=0,
                valid_rows=0,
                duplicate_rows=0,
                errors=[
                    CSVValidationError(
                        row_number=1,
                        field="header",
                        message=f"Missing required column(s): {', '.join(missing_cols)}",
                    )
                ],
                warnings=[],
                preview_rows=[],
                applied=False,
            ),
            [],
        )

    errors: list[CSVValidationError] = []
    warnings: list[str] = []
    preview_rows: list[dict[str, Any]] = []
    parsed_items: list[Any] = []
    duplicate_count = 0
    total_rows = 0

    if dataset_type == "transactions":
        existing_sigs = {
            (t.date.isoformat(), round(t.amount, 2), t.description.strip().lower())
            for t in base_dataset.transactions
        }
        seen_sigs: set[tuple[str, float, str]] = set()
        valid_types = {
            "income", "payroll", "rent", "tax", "supplier", "discretionary", "equipment", "expense"
        }

        for row_num, raw_row in enumerate(reader, start=2):
            total_rows += 1
            if total_rows > MAX_CSV_ROWS:
                errors.append(
                    CSVValidationError(
                        row_number=row_num,
                        field="file",
                        message=f"CSV exceeds maximum allowed {MAX_CSV_ROWS} rows per upload.",
                    )
                )
                break
            if total_rows > MAX_CSV_ROWS:
                errors.append(
                    CSVValidationError(
                        row_number=row_num,
                        field="file",
                        message=f"CSV exceeds maximum allowed {MAX_CSV_ROWS} rows per upload.",
                    )
                )
                break
            row = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in raw_row.items() if k}
            if all(v == "" for v in row.values()):
                warnings.append(f"Row {row_num}: skipped blank row.")
                continue

            row_errors: list[CSVValidationError] = []
            dt_val: date | None = None
            amt_val: float | None = None

            if not row.get("date"):
                row_errors.append(CSVValidationError(row_number=row_num, field="date", message="Missing date."))
            else:
                try:
                    dt_val = _parse_date(row["date"])
                except ValueError as exc:
                    row_errors.append(CSVValidationError(row_number=row_num, field="date", message=str(exc)))

            desc = row.get("description", "")
            if not desc:
                row_errors.append(
                    CSVValidationError(row_number=row_num, field="description", message="Missing description.")
                )

            if not row.get("amount"):
                row_errors.append(CSVValidationError(row_number=row_num, field="amount", message="Missing amount."))
            else:
                try:
                    amt_val = float(row["amount"].replace(",", "").replace("$", ""))
                    if amt_val == 0:
                        warnings.append(f"Row {row_num}: amount is 0.00.")
                except ValueError:
                    row_errors.append(
                        CSVValidationError(
                            row_number=row_num,
                            field="amount",
                            message=f"Invalid numeric amount '{row['amount']}'.",
                        )
                    )

            if row_errors:
                errors.extend(row_errors)
                continue

            assert dt_val is not None and amt_val is not None
            sig = (dt_val.isoformat(), round(amt_val, 2), desc.lower())
            if sig in existing_sigs or sig in seen_sigs:
                duplicate_count += 1
                warnings.append(f"Row {row_num}: duplicate transaction detected ({desc} on {dt_val.isoformat()}) — skipped.")
                continue
            seen_sigs.add(sig)

            tx_type = row.get("transaction_type", "").lower()
            if tx_type not in valid_types:
                tx_type = "income" if amt_val > 0 else "expense"

            tx = Transaction(
                id=row.get("id") or f"CSV-TX-{row_num}",
                date=dt_val,
                description=desc,
                amount=round(amt_val, 2),
                category=row.get("category") or ("Income" if amt_val > 0 else "Operating Expense"),
                counterparty=row.get("counterparty") or "Uploaded Counterparty",
                is_recurring=_parse_bool(row.get("is_recurring"), False),
                transaction_type=tx_type,  # type: ignore[arg-type]
            )
            parsed_items.append(tx)
            if len(preview_rows) < 25:
                preview_rows.append(tx.model_dump(mode="json"))

    else:
        existing_inv_sigs = {
            (i.client_name.strip().lower(), i.issue_date.isoformat(), round(i.amount, 2))
            for i in base_dataset.invoices
        }
        seen_inv_sigs: set[tuple[str, str, float]] = set()
        valid_statuses = {"paid", "open", "overdue"}

        for row_num, raw_row in enumerate(reader, start=2):
            total_rows += 1
            if total_rows > MAX_CSV_ROWS:
                errors.append(
                    CSVValidationError(
                        row_number=row_num,
                        field="file",
                        message=f"CSV exceeds maximum allowed {MAX_CSV_ROWS} rows per upload.",
                    )
                )
                break
            if total_rows > MAX_CSV_ROWS:
                errors.append(
                    CSVValidationError(
                        row_number=row_num,
                        field="file",
                        message=f"CSV exceeds maximum allowed {MAX_CSV_ROWS} rows per upload.",
                    )
                )
                break
            row = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in raw_row.items() if k}
            if all(v == "" for v in row.values()):
                warnings.append(f"Row {row_num}: skipped blank row.")
                continue

            row_errors = []
            client = row.get("client_name", "")
            if not client:
                row_errors.append(
                    CSVValidationError(row_number=row_num, field="client_name", message="Missing client_name.")
                )

            issue_dt: date | None = None
            due_dt: date | None = None
            paid_dt: date | None = None
            amt_val: float | None = None

            try:
                issue_dt = _parse_date(row["issue_date"]) if row.get("issue_date") else None
                if issue_dt is None:
                    row_errors.append(CSVValidationError(row_number=row_num, field="issue_date", message="Missing issue_date."))
            except ValueError as exc:
                row_errors.append(CSVValidationError(row_number=row_num, field="issue_date", message=str(exc)))

            try:
                due_dt = _parse_date(row["due_date"]) if row.get("due_date") else None
                if due_dt is None:
                    row_errors.append(CSVValidationError(row_number=row_num, field="due_date", message="Missing due_date."))
            except ValueError as exc:
                row_errors.append(CSVValidationError(row_number=row_num, field="due_date", message=str(exc)))

            if issue_dt and due_dt and due_dt < issue_dt:
                row_errors.append(
                    CSVValidationError(
                        row_number=row_num,
                        field="due_date",
                        message="due_date cannot be earlier than issue_date.",
                    )
                )

            try:
                amt_val = float(row["amount"].replace(",", "").replace("$", "")) if row.get("amount") else None
                if amt_val is None:
                    row_errors.append(CSVValidationError(row_number=row_num, field="amount", message="Missing amount."))
                elif amt_val <= 0:
                    row_errors.append(
                        CSVValidationError(row_number=row_num, field="amount", message="Invoice amount must be > 0.")
                    )
            except ValueError:
                row_errors.append(
                    CSVValidationError(
                        row_number=row_num,
                        field="amount",
                        message=f"Invalid numeric amount '{row.get('amount', '')}'.",
                    )
                )

            status = (row.get("status") or "open").lower()
            if status not in valid_statuses:
                row_errors.append(
                    CSVValidationError(
                        row_number=row_num,
                        field="status",
                        message=f"Invalid status '{status}'. Must be paid, open, or overdue.",
                    )
                )

            if row.get("paid_date"):
                try:
                    paid_dt = _parse_date(row["paid_date"])
                except ValueError as exc:
                    row_errors.append(CSVValidationError(row_number=row_num, field="paid_date", message=str(exc)))

            if row_errors:
                errors.extend(row_errors)
                continue

            assert issue_dt is not None and due_dt is not None and amt_val is not None
            sig = (client.lower(), issue_dt.isoformat(), round(amt_val, 2))
            if sig in existing_inv_sigs or sig in seen_inv_sigs:
                duplicate_count += 1
                warnings.append(
                    f"Row {row_num}: duplicate invoice detected ({client}, {issue_dt.isoformat()}, ${amt_val:,.2f}) — skipped."
                )
                continue
            seen_inv_sigs.add(sig)

            terms = int(row["payment_terms_days"]) if row.get("payment_terms_days", "").isdigit() else (due_dt - issue_dt).days
            inv = Invoice(
                id=row.get("id") or f"CSV-INV-{row_num}",
                client_name=client,
                issue_date=issue_dt,
                due_date=due_dt,
                amount=round(amt_val, 2),
                status=status,  # type: ignore[arg-type]
                paid_date=paid_dt,
                payment_terms_days=max(0, terms),
                is_biggest_client=_parse_bool(row.get("is_biggest_client"), False),
            )
            parsed_items.append(inv)
            if len(preview_rows) < 25:
                preview_rows.append(inv.model_dump(mode="json"))

    response = CSVUploadPreviewResponse(
        session_id=session_id,
        dataset_type=dataset_type,
        total_rows=total_rows,
        valid_rows=len(parsed_items),
        duplicate_rows=duplicate_count,
        errors=errors,
        warnings=warnings,
        preview_rows=preview_rows,
        applied=False,
    )
    return response, parsed_items


def infer_recurring_from_transactions(
    transactions: list[Transaction],
    as_of: date,
) -> list[RecurringItem]:
    """Infer future RecurringItem obligations/inflows from uploaded transactions.

    Groups by (counterparty, direction) where either `is_recurring` is True or
    at least 2 consistent transactions exist, then estimates cadence and next_date > as_of.
    """
    from datetime import timedelta
    import statistics

    groups: dict[tuple[str, str], list[Transaction]] = {}
    for tx in transactions:
        direction = "inflow" if tx.amount > 0 else "outflow"
        key = (tx.counterparty.strip().lower(), direction)
        groups.setdefault(key, []).append(tx)

    inferred: list[RecurringItem] = []
    idx = 1
    for (_cp_key, direction), items in groups.items():
        items_sorted = sorted(items, key=lambda t: t.date)
        has_flag = any(t.is_recurring for t in items_sorted)
        if not has_flag and len(items_sorted) < 2:
            continue

        amounts = [abs(t.amount) for t in items_sorted]
        mean_amt = statistics.mean(amounts)
        if mean_amt <= 0:
            continue
        if not has_flag and len(amounts) >= 2:
            stdev = statistics.pstdev(amounts)
            if stdev / mean_amt > 0.25:
                continue

        # Infer cadence from median date gap when >= 2 occurrences exist
        cadence: Literal["weekly", "biweekly", "monthly", "quarterly"] = "monthly"
        if len(items_sorted) >= 2:
            gaps = [
                (items_sorted[i].date - items_sorted[i - 1].date).days
                for i in range(1, len(items_sorted))
                if (items_sorted[i].date - items_sorted[i - 1].date).days > 0
            ]
            if gaps:
                med_gap = statistics.median(gaps)
                if med_gap <= 10:
                    cadence = "weekly"
                elif med_gap <= 20:
                    cadence = "biweekly"
                elif med_gap <= 45:
                    cadence = "monthly"
                else:
                    cadence = "quarterly"

        last_tx = items_sorted[-1]
        cur = last_tx.date
        step = 0
        while cur <= as_of and step < 120:
            step += 1
            if cadence == "weekly":
                cur = last_tx.date + timedelta(days=7 * step)
            elif cadence == "biweekly":
                cur = last_tx.date + timedelta(days=14 * step)
            elif cadence == "monthly":
                cur = add_months(last_tx.date, step)
            else:
                cur = add_months(last_tx.date, step * 3)

        inferred.append(
            RecurringItem(
                id=f"CSV-REC-{idx:03d}",
                name=last_tx.description,
                direction=direction,  # type: ignore[arg-type]
                amount=round(mean_amt, 2),
                cadence=cadence,
                next_date=cur,
                category=last_tx.category,
                counterparty=last_tx.counterparty,
                is_discretionary=(last_tx.transaction_type == "discretionary"),
                confidence=1.0 if direction == "outflow" else 0.85,
            )
        )
        idx += 1

    return inferred
