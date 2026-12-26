"""Repository for the `approvals` table and atomic HITL state transitions."""

import json
from typing import Any, Optional

from ..db.session import get_conn, utc_now_iso


def create_approval(
    approval_id: str,
    agent_id: str,
    tool_name: str,
    risk_tier: str,
    arguments: dict[str, Any],
    source: str,
    created_at: str,
    expires_at: str,
    db_path: Optional[str] = None,
) -> dict[str, Any]:
    args_json = json.dumps(arguments)
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO approvals (id, agent_id, tool_name, risk_tier, arguments_json, source, status, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)
            """,
            (approval_id, agent_id, tool_name, risk_tier, args_json, source, created_at, expires_at),
        )
    return {
        "id": approval_id,
        "agent_id": agent_id,
        "tool_name": tool_name,
        "risk_tier": risk_tier,
        "arguments_json": args_json,
        "source": source,
        "status": "PENDING",
        "created_at": created_at,
        "expires_at": expires_at,
    }


def list_approvals(limit: int = 100, db_path: Optional[str] = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM approvals ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def set_slack_ts(approval_id: str, slack_ts: str, db_path: Optional[str] = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute("UPDATE approvals SET slack_ts = ? WHERE id = ?", (slack_ts, approval_id))


def decide_approval_atomic(
    approval_id: str,
    decision: str,
    decided_by: str,
    db_path: Optional[str] = None,
) -> tuple[bool, Optional[dict[str, Any]], str]:
    """Atomically transition PENDING -> APPROVED/REJECTED if not expired."""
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
