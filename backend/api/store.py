from __future__ import annotations

import csv
import json
import os
import sqlite3
import time
from collections import OrderedDict
from pathlib import Path
from typing import Optional

from backend.api.schemas import BusinessDataset, BusinessProfile
from backend.forecasting.synthetic_data import generate_all_synthetic_businesses

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
TEMPLATES_DIR = DATA_DIR / "templates"
DEFAULT_DB_PATH = Path(os.getenv("DATABASE_PATH", str(DATA_DIR / "cashcast_demo.db")))


class DemoStore:
    """SQLite store for synthetic demonstration businesses + bounded ephemeral session overrides."""

    MAX_SESSIONS = 250
    SESSION_TTL_SECONDS = 7200  # 2 hours

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # Session-only store: never persisted to disk unless explicitly authorized
        self._session_datasets: OrderedDict[str, tuple[float, BusinessDataset]] = OrderedDict()
        self._ensure_initialized()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _ensure_initialized(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS demo_businesses (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    industry TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM demo_businesses").fetchone()[0]
            if count < 3:
                self.seed_demo_businesses(conn)

    def seed_demo_businesses(self, conn: Optional[sqlite3.Connection] = None) -> None:
        datasets = generate_all_synthetic_businesses()
        if conn is not None:
            for bid, ds in datasets.items():
                conn.execute(
                    """
                    INSERT OR REPLACE INTO demo_businesses (id, name, industry, payload_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (bid, ds.profile.name, ds.profile.industry, ds.model_dump_json()),
                )
            conn.commit()
            return
        with self._connect() as c:
            self.seed_demo_businesses(c)

    def list_profiles(self) -> list[BusinessProfile]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM demo_businesses ORDER BY id"
            ).fetchall()
        profiles = []
        for (payload,) in rows:
            ds = BusinessDataset.model_validate_json(payload)
            profiles.append(ds.profile)
        return profiles

    def _evict_expired_sessions(self) -> None:
        now = time.monotonic()
        expired = [
            k
            for k, (ts, _) in self._session_datasets.items()
            if now - ts > self.SESSION_TTL_SECONDS
        ]
        for k in expired:
            del self._session_datasets[k]
        while len(self._session_datasets) > self.MAX_SESSIONS:
            self._session_datasets.popitem(last=False)

    def get_business(self, business_id: str, session_id: Optional[str] = None) -> BusinessDataset:
        if session_id:
            self._evict_expired_sessions()
            session_key = f"{session_id}:{business_id}"
            if session_key in self._session_datasets:
                _, ds = self._session_datasets[session_key]
                self._session_datasets.move_to_end(session_key)
                self._session_datasets[session_key] = (time.monotonic(), ds)
                return ds.model_copy(deep=True)

        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM demo_businesses WHERE id = ?", (business_id,)
            ).fetchone()
        if not row:
            raise KeyError(f"Unknown business_id: {business_id}")
        return BusinessDataset.model_validate_json(row[0])

    def save_session_dataset(self, session_id: str, business_id: str, dataset: BusinessDataset) -> str:
        self._evict_expired_sessions()
        key = f"{session_id}:{business_id}"
        self._session_datasets[key] = (time.monotonic(), dataset.model_copy(deep=True))
        self._session_datasets.move_to_end(key)
        self._evict_expired_sessions()
        return key

    def clear_session_dataset(self, session_id: str, business_id: Optional[str] = None) -> None:
        if business_id:
            self._session_datasets.pop(f"{session_id}:{business_id}", None)
        else:
            prefix = f"{session_id}:"
            for k in list(self._session_datasets.keys()):
                if k.startswith(prefix):
                    del self._session_datasets[k]


def export_synthetic_artifacts() -> None:
    """Writes synthetic JSON files and CSV templates to data/ for transparency and downloads."""
    SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

    datasets = generate_all_synthetic_businesses()
    for bid, ds in datasets.items():
        out_path = SYNTHETIC_DIR / f"{bid}.json"
        out_path.write_text(ds.model_dump_json(indent=2), encoding="utf-8")

    tx_template = TEMPLATES_DIR / "transactions_template.csv"
    with tx_template.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "id",
            "date",
            "description",
            "amount",
            "category",
            "counterparty",
            "is_recurring",
            "transaction_type",
        ])
        writer.writerow([
            "TX-1001",
            "2026-11-15",
            "Client Retainer Payment",
            "8500.00",
            "Client Revenue",
            "MapleLeaf Retail Group",
            "true",
            "income",
        ])
        writer.writerow([
            "TX-1002",
            "2026-11-20",
            "Biweekly Payroll",
            "-4800.00",
            "Payroll",
            "Team Payroll",
            "true",
            "payroll",
        ])

    inv_template = TEMPLATES_DIR / "invoices_template.csv"
    with inv_template.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "id",
            "client_name",
            "issue_date",
            "due_date",
            "amount",
            "status",
            "paid_date",
            "payment_terms_days",
            "is_biggest_client",
        ])
        writer.writerow([
            "INV-2001",
            "MapleLeaf Retail Group",
            "2026-11-01",
            "2026-12-01",
            "12500.00",
            "open",
            "",
            "30",
            "true",
        ])
        writer.writerow([
            "INV-2002",
            "Harbourview Tech",
            "2026-10-15",
            "2026-11-05",
            "4200.00",
            "paid",
            "2026-11-09",
            "21",
            "false",
        ])


if __name__ == "__main__":
    export_synthetic_artifacts()
    store = DemoStore()
    store.seed_demo_businesses()
    print("Initialized DemoStore with businesses:", [p.id for p in store.list_profiles()])
