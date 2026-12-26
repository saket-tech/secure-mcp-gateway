"""Integration tests for real MCP JSON-RPC protocol, live HITL wakeup, and PR review control flow."""

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.core.config import Settings
from app.db.session import init_db
from app.main import create_app
from app.repositories.approvals_repo import list_approvals
from app.repositories.audit_repo import list_audit_logs
from app.services.pr_review_service import process_pr_review


def _configure_temp_dbs(tmp_path, monkeypatch):
    db = str(tmp_path / "mcp.db")
    sandbox_db = str(tmp_path / "sandbox.db")
    test_settings = Settings(db_path=db, sandbox_db_path=sandbox_db)
    monkeypatch.setattr("app.core.config.settings", test_settings)
    monkeypatch.setattr("app.db.session.settings", test_settings)
    monkeypatch.setattr("app.services.approval_service.settings", test_settings)
    monkeypatch.setattr("app.services.pr_review_service.settings", test_settings)
    init_db(db, sandbox_db)
    return db, sandbox_db


def test_mcp_protocol_initialize_and_tools_list(tmp_path, monkeypatch):
    _configure_temp_dbs(tmp_path, monkeypatch)
    headers = {"Accept": "application/json, text/event-stream"}
    with TestClient(create_app()) as client:
        init_resp = client.post(
            "/mcp/",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1.0"}},
            },
        )
        assert init_resp.status_code == 200
        assert "serverInfo" in init_resp.json()["result"]

        tools_resp = client.post(
            "/mcp/",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        assert tools_resp.status_code == 200
        names = {t["name"] for t in tools_resp.json()["result"]["tools"]}
        assert {"read_pr_diff", "post_pr_comment", "merge_pr", "drop_table"} <= names

        green_call = client.post(
            "/mcp/",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "read_pr_diff", "arguments": {"repo": "org/repo", "pr_number": 7, "agent_id": "mcp-test"}},
            },
        )
        assert green_call.status_code == 200
        payload = json.loads(green_call.json()["result"]["content"][0]["text"])
        assert payload["status"] == "EXECUTED"
        assert payload["risk_tier"] == "GREEN"


def test_mcp_red_tool_blocks_and_wakes_on_hitl_approval(tmp_path, monkeypatch):
    async def _run():
        db, _ = _configure_temp_dbs(tmp_path, monkeypatch)
        app = create_app()
        headers = {"Accept": "application/json, text/event-stream"}

        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                tok_resp = await client.post("/auth/token", json={"username": "admin-user", "password": "admin123"})
                admin_tok = tok_resp.json()["access_token"]

                async def _approve_when_created():
                    for _ in range(30):
                        rows = list_approvals(db_path=db)
                        pending = [r for r in rows if r["status"] == "PENDING"]
                        if pending:
                            return await client.post(
                                f"/approvals/{pending[0]['id']}/decide",
                                headers={"Authorization": f"Bearer {admin_tok}"},
                                json={"decision": "APPROVED"},
                            )
                        await asyncio.sleep(0.05)
                    raise AssertionError("Pending approval was never created")

                mcp_task = asyncio.create_task(
                    client.post(
                        "/mcp/",
                        headers=headers,
                        json={
                            "jsonrpc": "2.0",
                            "id": 4,
                            "method": "tools/call",
                            "params": {"name": "drop_table", "arguments": {"table_name": "temp_logs", "agent_id": "mcp-hitl"}},
                        },
                    )
                )
                approve_resp = await _approve_when_created()
                assert approve_resp.status_code == 200

                mcp_resp = await mcp_task
                assert mcp_resp.status_code == 200
                result_payload = json.loads(mcp_resp.json()["result"]["content"][0]["text"])
                assert result_payload["status"] == "EXECUTED"
                assert result_payload["result"]["sandbox_db"]["dropped"] is True

    asyncio.run(_run())


def test_pr_review_recommendation_affects_ttl_and_failure_step_logged(tmp_path, monkeypatch):
    async def _run():
        db, _ = _configure_temp_dbs(tmp_path, monkeypatch)

        async def _fake_review(repo, pr_num, diff_text):
            return {
                "summary": "Modifies auth flow",
                "recommendation": "REQUEST_CHANGES: missing test",
                "review_comment": "Please add a unit test.",
            }

        monkeypatch.setattr("app.services.pr_review_service.review_pr_diff_with_gemini", _fake_review)
        await process_pr_review("org/repo", 99, "https://github.com/org/repo/pull/99")

        approvals = list_approvals(db_path=db)
        assert len(approvals) == 1
        logs = list_audit_logs(db_path=db)
        queued = [l for l in logs if l["event_type"] == "auto_merge_pr_queued"][0]
        details = json.loads(queued["details_json"])
        assert details["urgent"] is True
        assert details["ttl_seconds"] == 150

        async def _broken_review(repo, pr_num, diff_text):
            raise RuntimeError("boom")

        monkeypatch.setattr("app.services.pr_review_service.review_pr_diff_with_gemini", _broken_review)
        await process_pr_review("org/repo", 100, None)
        logs_after = list_audit_logs(db_path=db)
        err_log = [l for l in logs_after if l["event_type"] == "pr_review_error"][0]
        assert err_log["tool_name"] == "ai_review"

    asyncio.run(_run())
