"""SQLite persistence, schema initialization, and atomic HITL state transitions."""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator, Optional

import bcrypt

from .config import settings

DEFAULT_POLICIES = [
    ("read_pr_diff", "GREEN", "Read-only pull request diff inspection"),
    ("post_pr_comment", "YELLOW", "Non-destructive PR comment creation"),
    ("merge_pr", "RED", "Merges code into protected branches"),
    ("drop_table", "RED", "Destructive database schema operation"),
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn(db_path: Optional[str] = None) -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(db_path or settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Optional[str] = None) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin', 'reviewer', 'viewer')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS policies (
                tool_name TEXT PRIMARY KEY,
                risk_tier TEXT NOT NULL CHECK(risk_tier IN ('GREEN', 'YELLOW', 'RED')),
                description TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                risk_tier TEXT NOT NULL,
                arguments_json TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'mcp',
                status TEXT NOT NULL CHECK(status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED', 'EXECUTED')),
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                decided_by TEXT,
                decided_at TEXT,
                executed_at TEXT,
                execution_result TEXT,
                slack_ts TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                actor TEXT NOT NULL,
                event_type TEXT NOT NULL,
                tool_name TEXT,
                risk_tier TEXT,
                status TEXT NOT NULL,
                details_json TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_approvals_status_expires ON approvals(status, expires_at);
            CREATE INDEX IF NOT EXISTS idx_audit_logs_timestamp ON audit_logs(timestamp);
            """
        )
        now = utc_now_iso()
        for tool_name, tier, desc in DEFAULT_POLICIES:
            conn.execute(
                """
                INSERT OR IGNORE INTO policies (tool_name, risk_tier, description, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (tool_name, tier, desc, now),
            )

        demo_users = [
            ("admin-user", "admin123", "admin"),
            ("reviewer-user", "reviewer123", "reviewer"),
            ("viewer-user", "viewer123", "viewer"),
        ]
        for username, raw_pw, role in demo_users:
            pw_hash = bcrypt.hashpw(raw_pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, username, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), username, pw_hash, role, now),
            )


def decide_approval_atomic(
    approval_id: str,
    decision: str,
    decided_by: str,
    db_path: Optional[str] = None,
) -> tuple[bool, Optional[dict[str, Any]], str]:
    """Atomically transition PENDING -> APPROVED/REJECTED if not expired.

    Returns (success, row_dict, reason).
    """
    if decision not in ("APPROVED", "REJECTED"):
        raise ValueError("Decision must be APPROVED or REJECTED")

    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE approvals
            SET status = ?, decided_by = ?, decided_at = ?
            WHERE id = ? AND status = 'PENDING' AND expires_at > ?
            """,
            (decision, decided_by, now, approval_id, now),
        )
        if cur.rowcount == 1:
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
            return True, dict(row), "ok"

        existing = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        if not existing:
            return False, None, "not_found"

        row_dict = dict(existing)
        if row_dict["status"] == "PENDING" and row_dict["expires_at"] <= now:
            conn.execute("UPDATE approvals SET status = 'EXPIRED' WHERE id = ? AND status = 'PENDING'", (approval_id,))
            row_dict["status"] = "EXPIRED"
            return False, row_dict, "expired"

        return False, row_dict, f"already_{row_dict['status'].lower()}"


def mark_approval_executed(
    approval_id: str,
    result: dict[str, Any],
    db_path: Optional[str] = None,
) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE approvals
            SET status = 'EXECUTED', executed_at = ?, execution_result = ?
            WHERE id = ? AND status = 'APPROVED'
            """,
            (now, json.dumps(result), approval_id),
        )
        return cur.rowcount == 1


def verify_user_credentials(
    username: str,
    password: str,
    db_path: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not row:
        return None
    if not bcrypt.checkpw(password.encode("utf-8"), row["password_hash"].encode("utf-8")):
        return None
    return dict(row)


def sweep_expired_approvals(db_path: Optional[str] = None) -> list[str]:
    """Mark all overdue PENDING approvals as EXPIRED and return their IDs."""
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT id FROM approvals WHERE status = 'PENDING' AND expires_at <= ?",
            (now,),
        ).fetchall()
        expired_ids = [r["id"] for r in rows]
        if expired_ids:
            conn.execute(
                "UPDATE approvals SET status = 'EXPIRED' WHERE status = 'PENDING' AND expires_at <= ?",
                (now,),
            )
    return expired_ids


def write_audit_log(
    actor: str,
    event_type: str,
    status: str,
    details: dict[str, Any],
    tool_name: Optional[str] = None,
    risk_tier: Optional[str] = None,
    db_path: Optional[str] = None,
) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (timestamp, actor, event_type, tool_name, risk_tier, status, details_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (utc_now_iso(), actor, event_type, tool_name, risk_tier, status, json.dumps(details)),
        )
