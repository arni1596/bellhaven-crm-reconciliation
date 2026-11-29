"""Build a point-in-time SQLite extract and run the read-only sales reports.

The extract is not a warehouse. It is rebuilt from a saved pre-change account
file, a read-only account download, and the local decision ledger. It stores
no phone numbers and no contacts.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .normalize import address_key, money

REPORT_DIR = Path(__file__).resolve().parent.parent / "queries"
REPORT_FILES = (
    "reconciliation.sql",
    "ownership_quality.sql",
    "duplicate_risks.sql",
    "chow_integrity.sql",
    "executive_summary.sql",
)

SCHEMA = """
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE accounts (
    snapshot TEXT NOT NULL,
    account_id TEXT NOT NULL,
    name TEXT,
    parent_id TEXT,
    parent_name TEXT,
    billing_street TEXT,
    billing_city TEXT,
    billing_state TEXT,
    billing_zip TEXT,
    location_key TEXT,
    status TEXT,
    lifetime_revenue REAL,
    outstanding_ar REAL,
    chow_current_account TEXT,
    duplicate_of_account TEXT,
    care_type TEXT,
    PRIMARY KEY (snapshot, account_id)
);
CREATE TABLE proposals (
    key TEXT PRIMARY KEY,
    category TEXT,
    status TEXT NOT NULL,
    title TEXT,
    action_type TEXT,
    operation_class TEXT NOT NULL,
    created_account_id TEXT,
    decided_at TEXT,
    verified INTEGER
);
CREATE TABLE decisions (
    id INTEGER PRIMARY KEY,
    proposal_key TEXT NOT NULL,
    action TEXT NOT NULL,
    note TEXT,
    created_at TEXT
);
"""


def operation_class(status: str, action: dict) -> str:
    """One business operation, not one HTTP call."""
    kind = (action or {}).get("type") or ""
    body = (action or {}).get("body") or {}
    if status == "rejected":
        return "rejected"
    if status == "pending":
        return "unresolved"
    if status == "superseded":
        return "superseded"
    if status != "applied":
        return "other"
    if kind == "create":
        return "created_account"
    if kind == "chow":
        return "chow"
    if kind == "duplicate":
        return "duplicate_inactivation"
    if kind == "patch" and body.get("status") == "Needs Review":
        return "needs_review"
    if kind == "patch" and "parent_id" in body and "name" in body:
        return "parent_and_name"
    if kind == "patch" and "parent_id" in body:
        return "parent_correction"
    if kind == "patch":
        return "field_correction"
    return "other"


def _account_row(snapshot: str, account: dict) -> tuple:
    street = account.get("billing_street") or ""
    city = account.get("billing_city") or ""
    state = account.get("billing_state") or ""
    return (
        snapshot,
        account.get("account_id"),
        account.get("name") or "",
        account.get("parent_id") or "",
        account.get("parent_name") or "",
        street,
        city,
        state,
        account.get("billing_zip") or "",
        address_key(street, city, state),
        account.get("status") or "",
        money(account.get("lifetime_revenue")),
        money(account.get("outstanding_ar")),
        account.get("chow_current_account") or "",
        account.get("duplicate_of_account") or "",
        account.get("care_type") or "",
    )


def load_reporting(
    conn: sqlite3.Connection,
    *,
    before: list[dict],
    after: list[dict],
    proposals: list[dict],
    decisions: list[dict],
    source: str,
    extracted_at: str | None = None,
) -> None:
    conn.executescript(SCHEMA)
    conn.execute("DELETE FROM meta")
    conn.execute("DELETE FROM accounts")
    conn.execute("DELETE FROM proposals")
    conn.execute("DELETE FROM decisions")
    stamp = extracted_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    meta = {
        "extracted_at": stamp,
        "source": source,
        "note": "Point-in-time extract. Not a continuously synchronized warehouse.",
        "accounts_before": str(len(before)),
        "accounts_after": str(len(after)),
    }
    conn.executemany("INSERT INTO meta (key, value) VALUES (?, ?)", meta.items())
    conn.executemany(
        """
        INSERT INTO accounts (
            snapshot, account_id, name, parent_id, parent_name, billing_street, billing_city,
            billing_state, billing_zip, location_key, status, lifetime_revenue, outstanding_ar,
            chow_current_account, duplicate_of_account, care_type
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [_account_row("before", row) for row in before] + [_account_row("after", row) for row in after],
    )
    conn.executemany(
        """
        INSERT INTO proposals (
            key, category, status, title, action_type, operation_class, created_account_id, decided_at, verified
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                row["key"],
                row.get("category") or "",
                row["status"],
                row.get("title") or "",
                row.get("action_type") or "",
                row.get("operation_class") or operation_class(row["status"], row.get("action") or {}),
                row.get("created_account_id") or "",
                row.get("decided_at") or "",
                1 if row.get("verified") else 0,
            )
            for row in proposals
        ],
    )
    conn.executemany(
        "INSERT INTO decisions (id, proposal_key, action, note, created_at) VALUES (?, ?, ?, ?, ?)",
        [
            (row["id"], row["proposal_key"], row["action"], row.get("note") or "", row.get("created_at") or "")
            for row in decisions
        ],
    )
    conn.commit()


def proposals_from_ledger(ledger: sqlite3.Connection) -> tuple[list[dict], list[dict]]:
    proposals = []
    for row in ledger.execute("SELECT key, category, status, title, payload, result, decided_at FROM proposals"):
        payload = json.loads(row["payload"])
        action = payload.get("action") or {}
        result = json.loads(row["result"]) if row["result"] else {}
        if not isinstance(result, dict):
            result = {}
        proposals.append(
            {
                "key": row["key"],
                "category": row["category"],
                "status": row["status"],
                "title": row["title"],
                "action": action,
                "action_type": action.get("type") or "",
                "operation_class": operation_class(row["status"], action),
                "created_account_id": result.get("created") or "",
                "decided_at": row["decided_at"] or "",
                "verified": bool(result.get("verified")),
            }
        )
    decisions = [dict(row) for row in ledger.execute("SELECT id, proposal_key, action, note, created_at FROM decisions ORDER BY id")]
    return proposals, decisions


def split_sql(text: str) -> list[str]:
    statements = []
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        current.append(line)
        if stripped.endswith(";"):
            statement = "\n".join(current).strip().rstrip(";").strip()
            if statement:
                statements.append(statement)
            current = []
    tail = "\n".join(current).strip().rstrip(";").strip()
    if tail:
        statements.append(tail)
    return statements


def run_sql(conn: sqlite3.Connection, text: str) -> list[list[dict]]:
    results = []
    for statement in split_sql(text):
        cursor = conn.execute(statement)
        if cursor.description is None:
            continue
        columns = [item[0] for item in cursor.description]
        results.append([dict(zip(columns, row)) for row in cursor.fetchall()])
    return results


def run_report_file(conn: sqlite3.Connection, name: str) -> list[list[dict]]:
    return run_sql(conn, (REPORT_DIR / name).read_text())


def build_live_extract(report_path: Path, ledger_path: Path, before_path: Path) -> str:
    """Read the CRM. Do not write to it."""
    from .config import load_env_file
    from .crm import CrmClient

    load_env_file()
    before_raw = json.loads(before_path.read_text())
    before = before_raw["data"] if isinstance(before_raw, dict) else before_raw
    after = CrmClient().list_accounts()
    ledger = sqlite3.connect(ledger_path)
    ledger.row_factory = sqlite3.Row
    proposals, decisions = proposals_from_ledger(ledger)
    ledger.close()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    if report_path.exists():
        report_path.unlink()
    conn = sqlite3.connect(report_path)
    load_reporting(
        conn,
        before=before,
        after=after,
        proposals=proposals,
        decisions=decisions,
        source="local pre-change snapshot plus read-only GET /accounts",
    )
    conn.close()
    return str(report_path)
