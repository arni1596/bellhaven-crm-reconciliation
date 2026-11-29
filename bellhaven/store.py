"""SQLite ledger for proposals, decisions, and CRM operation ids."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

OPEN_STATUSES = ("pending", "failed", "blocked_stale", "needs_reconsideration")


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: str | Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            website_count INTEGER,
            crm_count INTEGER,
            proposal_count INTEGER,
            confirmed_count INTEGER,
            source TEXT,
            error TEXT
        );
        CREATE TABLE IF NOT EXISTS proposals (
            key TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            confidence TEXT,
            executable INTEGER NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL,
            fingerprint TEXT NOT NULL,
            payload TEXT NOT NULL,
            decision_note TEXT,
            decided_at TEXT,
            result TEXT,
            last_error TEXT,
            updated_at TEXT NOT NULL,
            run_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY,
            proposal_key TEXT NOT NULL,
            action TEXT NOT NULL,
            note TEXT,
            fingerprint TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS operations (
            id INTEGER PRIMARY KEY,
            proposal_key TEXT NOT NULL,
            step TEXT NOT NULL,
            method TEXT,
            path TEXT,
            request_json TEXT,
            response_json TEXT,
            verified INTEGER NOT NULL DEFAULT 0,
            error TEXT,
            created_at TEXT NOT NULL
        );
        """
    )
    return conn


def start_run(conn: sqlite3.Connection, source: str) -> int:
    cur = conn.execute(
        "INSERT INTO runs (started_at, source) VALUES (?, ?)",
        (utcnow(), source),
    )
    conn.commit()
    return int(cur.lastrowid)


def finish_run(conn: sqlite3.Connection, run_id: int, **fields) -> None:
    assignments = ", ".join(f"{key} = ?" for key in fields)
    conn.execute(
        f"UPDATE runs SET finished_at = ?, {assignments} WHERE id = ?",
        [utcnow(), *fields.values(), run_id],
    )
    conn.commit()


def _upsert_payload(conn, proposal: dict, status: str, run_id: int, note: str | None = None) -> None:
    conn.execute(
        """
        INSERT INTO proposals (
            key, category, confidence, executable, title, status, fingerprint, payload,
            decision_note, updated_at, run_id, last_error, result
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
        ON CONFLICT(key) DO UPDATE SET
            category = excluded.category,
            confidence = excluded.confidence,
            executable = excluded.executable,
            title = excluded.title,
            status = excluded.status,
            fingerprint = excluded.fingerprint,
            payload = excluded.payload,
            decision_note = COALESCE(?, proposals.decision_note),
            updated_at = excluded.updated_at,
            run_id = excluded.run_id,
            last_error = NULL
        """,
        (
            proposal["key"],
            proposal["category"],
            proposal["confidence"],
            1 if proposal["executable"] else 0,
            proposal["title"],
            status,
            proposal["fingerprint"],
            json.dumps(proposal),
            note,
            utcnow(),
            run_id,
            note,
        ),
    )


def sync_proposals(conn: sqlite3.Connection, proposals: list[dict], run_id: int) -> dict:
    incoming = {item["key"]: item for item in proposals}
    existing = {
        row["key"]: row
        for row in conn.execute("SELECT key, status, fingerprint FROM proposals")
    }
    counts = {"inserted": 0, "refreshed": 0, "rejected_kept": 0, "reconsider": 0, "superseded": 0}
    for key, proposal in incoming.items():
        row = existing.get(key)
        if row is None:
            _upsert_payload(conn, proposal, "pending", run_id)
            counts["inserted"] += 1
            continue
        status = row["status"]
        same = row["fingerprint"] == proposal["fingerprint"]
        if status == "applying":
            continue
        if status == "rejected" and same:
            conn.execute(
                "UPDATE proposals SET run_id = ?, updated_at = ? WHERE key = ?",
                (run_id, utcnow(), key),
            )
            counts["rejected_kept"] += 1
            continue
        if status == "rejected" and not same:
            _upsert_payload(conn, proposal, "needs_reconsideration", run_id)
            _decision(conn, key, "reconsider", "Underlying evidence changed after a rejection.", proposal["fingerprint"])
            counts["reconsider"] += 1
            continue
        if status == "applied" and same:
            # The same discrepancy is present again. The earlier write did not stick.
            _upsert_payload(conn, proposal, "pending", run_id, "Previously applied, but the discrepancy is present again.")
            counts["refreshed"] += 1
            continue
        if status == "applied" and not same:
            _upsert_payload(conn, proposal, "needs_reconsideration", run_id)
            counts["reconsider"] += 1
            continue
        if status in OPEN_STATUSES or status == "superseded":
            _upsert_payload(conn, proposal, "pending", run_id)
            counts["refreshed"] += 1
    for key, row in existing.items():
        if key in incoming:
            continue
        if row["status"] not in OPEN_STATUSES:
            continue
        restored = _completed_disposition(conn, key) if row["status"] == "needs_reconsideration" else None
        if restored:
            conn.execute(
                "UPDATE proposals SET status = ?, updated_at = ?, run_id = ? WHERE key = ?",
                (restored, utcnow(), run_id, key),
            )
            counts["refreshed"] += 1
            continue
        conn.execute(
            "UPDATE proposals SET status = 'superseded', updated_at = ?, run_id = ? WHERE key = ?",
            (utcnow(), run_id, key),
        )
        counts["superseded"] += 1
    conn.commit()
    return counts


def _completed_disposition(conn, key: str) -> str | None:
    """Return apply or reject when a finished decision is no longer proposed.

    A later run can mark that row needs_reconsideration because the basis
    changed after the write. Once the generator stops emitting it, the
    finished disposition stands.
    """
    row = conn.execute(
        """
        SELECT action FROM decisions
        WHERE proposal_key = ? AND action IN ('apply', 'reject')
        ORDER BY id DESC LIMIT 1
        """,
        (key,),
    ).fetchone()
    if row is None:
        return None
    return "applied" if row["action"] == "apply" else "rejected"


def _decision(conn, key: str, action: str, note: str, fingerprint: str) -> None:
    conn.execute(
        "INSERT INTO decisions (proposal_key, action, note, fingerprint, created_at) VALUES (?, ?, ?, ?, ?)",
        (key, action, note, fingerprint, utcnow()),
    )


def list_proposals(conn, status: str | None = None) -> list[dict]:
    if status:
        rows = conn.execute(
            "SELECT payload, status, last_error, result, decision_note, decided_at FROM proposals WHERE status = ? ORDER BY category, title",
            (status,),
        )
    else:
        rows = conn.execute(
            "SELECT payload, status, last_error, result, decision_note, decided_at FROM proposals ORDER BY category, title"
        )
    items = []
    for row in rows:
        item = json.loads(row["payload"])
        item["status"] = row["status"]
        item["last_error"] = row["last_error"]
        item["result"] = json.loads(row["result"]) if row["result"] else None
        item["decision_note"] = row["decision_note"]
        item["decided_at"] = row["decided_at"]
        items.append(item)
    return items


def get_proposal(conn, key: str) -> dict | None:
    row = conn.execute("SELECT * FROM proposals WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    item = json.loads(row["payload"])
    item["status"] = row["status"]
    item["last_error"] = row["last_error"]
    item["result"] = json.loads(row["result"]) if row["result"] else None
    item["decision_note"] = row["decision_note"]
    item["fingerprint"] = row["fingerprint"]
    return item


def claim(conn, key: str) -> bool:
    cur = conn.execute(
        "UPDATE proposals SET status = 'applying', updated_at = ? WHERE key = ? AND status IN ('pending', 'failed', 'needs_reconsideration')",
        (utcnow(), key),
    )
    conn.commit()
    return cur.rowcount == 1


def mark_rejected(conn, key: str, note: str) -> None:
    row = get_proposal(conn, key)
    if row is None:
        raise KeyError(key)
    if row["status"] not in (*OPEN_STATUSES, "pending"):
        raise ValueError(f"{key} is {row['status']}, not open for rejection")
    conn.execute(
        "UPDATE proposals SET status = 'rejected', decision_note = ?, decided_at = ?, updated_at = ?, last_error = NULL WHERE key = ?",
        (note, utcnow(), utcnow(), key),
    )
    _decision(conn, key, "reject", note, row["fingerprint"])
    conn.commit()


def mark_applied(conn, key: str, result: dict, note: str) -> None:
    row = get_proposal(conn, key)
    conn.execute(
        "UPDATE proposals SET status = 'applied', result = ?, decision_note = ?, decided_at = ?, updated_at = ?, last_error = NULL WHERE key = ?",
        (json.dumps(result), note, utcnow(), utcnow(), key),
    )
    _decision(conn, key, "apply", note, row["fingerprint"] if row else "")
    conn.commit()


def mark_failed(conn, key: str, error: str, status: str = "failed") -> None:
    conn.execute(
        "UPDATE proposals SET status = ?, last_error = ?, updated_at = ? WHERE key = ?",
        (status, error, utcnow(), key),
    )
    _decision(conn, key, status, error, "")
    conn.commit()


def log_operation(conn, key: str, step: str, method: str, path: str, request: dict, response: dict | None, verified: bool, error: str = "") -> int:
    cur = conn.execute(
        """
        INSERT INTO operations (proposal_key, step, method, path, request_json, response_json, verified, error, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (key, step, method, path, json.dumps(request), json.dumps(response) if response is not None else None, 1 if verified else 0, error, utcnow()),
    )
    conn.commit()
    return int(cur.lastrowid)


def operations_for(conn, key: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM operations WHERE proposal_key = ? ORDER BY id",
        (key,),
    ).fetchall()
    return [dict(row) for row in rows]


def acknowledged_no_write(conn, key: str, note: str) -> None:
    row = get_proposal(conn, key)
    if row is None:
        raise KeyError(key)
    conn.execute(
        "UPDATE proposals SET status = 'applied', result = ?, decision_note = ?, decided_at = ?, updated_at = ? WHERE key = ?",
        (json.dumps({"wrote": False}), note, utcnow(), utcnow(), key),
    )
    _decision(conn, key, "acknowledge", note, row["fingerprint"])
    conn.commit()
