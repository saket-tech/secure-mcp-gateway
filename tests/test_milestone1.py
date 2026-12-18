"""Milestone 1 verification tests: fail-closed policy, Pydantic, rate limiter, atomic HITL."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.database import decide_approval_atomic, get_conn, init_db, mark_approval_executed
from app.security import SlidingWindowRateLimiter, classify_tool_risk, validate_tool_arguments


def test_fail_closed_risk_classifier(tmp_path):
    db = str(tmp_path / "test.db")
    init_db(db)
    assert classify_tool_risk("read_pr_diff", db) == "GREEN"
    assert classify_tool_risk("post_pr_comment", db) == "YELLOW"
    assert classify_tool_risk("merge_pr", db) == "RED"
    assert classify_tool_risk("unknown_dangerous_tool", db) == "RED"


def test_pydantic_strict_validation():
    valid = validate_tool_arguments("read_pr_diff", {"repo": "org/repo", "pr_number": 42})
    assert valid["pr_number"] == 42

    with pytest.raises(ValidationError):
        validate_tool_arguments("read_pr_diff", {"repo": "org/repo", "pr_number": 42, "extra": "bad"})

    with pytest.raises(ValidationError):
        validate_tool_arguments("drop_table", {"table_name": "users; DROP TABLE logs;"})


def test_sliding_window_rate_limiter():
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    assert limiter.allow("agent-1") == (True, 1)
    assert limiter.allow("agent-1") == (True, 0)
    assert limiter.allow("agent-1") == (False, 0)
    assert limiter.allow("agent-2") == (True, 1)


def test_atomic_hitl_idempotency(tmp_path):
    db = str(tmp_path / "test.db")
    init_db(db)
    now = datetime.now(timezone.utc)
    expires = (now + timedelta(minutes=5)).isoformat()
    with get_conn(db) as conn:
        conn.execute(
            """
            INSERT INTO approvals (id, agent_id, tool_name, risk_tier, arguments_json, source, status, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("app-1", "agent-x", "merge_pr", "RED", "{}", "mcp", "PENDING", now.isoformat(), expires),
        )

    ok1, row1, reason1 = decide_approval_atomic("app-1", "APPROVED", "manager-1", db)
    assert ok1 is True
    assert reason1 == "ok"
    assert row1["status"] == "APPROVED"

    ok2, row2, reason2 = decide_approval_atomic("app-1", "APPROVED", "manager-2", db)
    assert ok2 is False
    assert reason2 == "already_approved"

    assert mark_approval_executed("app-1", {"merged": True}, db) is True
    assert mark_approval_executed("app-1", {"merged": True}, db) is False
