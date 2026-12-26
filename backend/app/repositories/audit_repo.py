"""Repository for the `audit_logs` table."""

import csv
import io
import json
from typing import Any, Optional

from ..db.session import get_conn, utc_now_iso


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


def list_audit_logs(limit: int = 200, db_path: Optional[str] = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def export_audit_csv_string(db_path: Optional[str] = None) -> str:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC").fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "timestamp", "actor", "event_type", "tool_name", "risk_tier", "status", "details_json"])
    for r in rows:
        writer.writerow([r["id"], r["timestamp"], r["actor"], r["event_type"], r["tool_name"], r["risk_tier"], r["status"], r["details_json"]])
    return buf.getvalue()
