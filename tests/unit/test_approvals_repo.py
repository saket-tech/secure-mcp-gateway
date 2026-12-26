"""Unit tests for approvals_repo atomic CAS and TTL sweeper."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.db.session import init_db
from app.repositories.approvals_repo import (
    create_approval,
    decide_approval_atomic,
    mark_approval_executed,
    sweep_expired_approvals,
)


def test_atomic_hitl_idempotency_and_sweeper(tmp_path):
    db = str(tmp_path / "test.db")
    sandbox_db = str(tmp_path / "sandbox.db")
    init_db(db, sandbox_db)
    now = datetime.now(timezone.utc)

    create_approval(
        approval_id="app-1",
        agent_id="agent-x",
        tool_name="merge_pr",
        risk_tier="RED",
        arguments={},
        source="mcp",
        created_at=now.isoformat(),
        expires_at=(now + timedelta(minutes=5)).isoformat(),
        db_path=db,
    )

    ok1, row1, reason1 = decide_approval_atomic("app-1", "APPROVED", "manager-1", db)
    assert ok1 is True
    assert reason1 == "ok"
    assert row1["status"] == "APPROVED"

    ok2, _, reason2 = decide_approval_atomic("app-1", "APPROVED", "manager-2", db)
    assert ok2 is False
    assert reason2 == "already_approved"

    assert mark_approval_executed("app-1", {"merged": True}, db) is True
    assert mark_approval_executed("app-1", {"merged": True}, db) is False

    create_approval(
        approval_id="app-expired",
        agent_id="agent-x",
        tool_name="merge_pr",
        risk_tier="RED",
        arguments={},
        source="mcp",
        created_at=(now - timedelta(minutes=10)).isoformat(),
        expires_at=(now - timedelta(minutes=5)).isoformat(),
        db_path=db,
    )
    expired = sweep_expired_approvals(db)
    assert "app-expired" in expired
