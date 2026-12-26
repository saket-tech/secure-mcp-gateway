"""Unit tests for fail-closed risk classification, Pydantic schemas, and guarded sandbox drop."""

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.db.session import drop_sandbox_table, get_sandbox_conn, init_db
from app.services.risk_service import classify_tool_risk, validate_tool_arguments


def test_fail_closed_risk_classifier(tmp_path):
    db = str(tmp_path / "test.db")
    sandbox_db = str(tmp_path / "sandbox.db")
    init_db(db, sandbox_db)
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


def test_guarded_drop_sandbox_table(tmp_path):
    db = str(tmp_path / "test.db")
    sandbox_db = str(tmp_path / "sandbox.db")
    init_db(db, sandbox_db)

    with pytest.raises(ValueError):
        drop_sandbox_table("users", sandbox_db)

    res = drop_sandbox_table("temp_logs", sandbox_db)
    assert res == {"dropped": True, "table_name": "temp_logs", "database": "sandbox"}

    with get_sandbox_conn(sandbox_db) as sconn:
        row = sconn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='temp_logs'").fetchone()
    assert row is None
