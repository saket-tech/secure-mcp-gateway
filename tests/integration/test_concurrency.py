"""Concurrency integration test: 20-thread race on HITL approval -> 1x 200, 19x 409."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.core.config import Settings
from app.db.session import init_db
from app.main import create_app


def test_20_thread_concurrent_approval_race(tmp_path, monkeypatch):
    db = str(tmp_path / "race.db")
    sandbox_db = str(tmp_path / "sandbox.db")
    test_settings = Settings(db_path=db, sandbox_db_path=sandbox_db)
    monkeypatch.setattr("app.core.config.settings", test_settings)
    monkeypatch.setattr("app.db.session.settings", test_settings)
    init_db(db, sandbox_db)

    with TestClient(create_app()) as client:
        admin_tok = client.post("/auth/token", json={"username": "admin-user", "password": "admin123"}).json()["access_token"]

        inv = client.post(
            "/mcp/invoke",
            json={"agent_id": "race-agent", "tool_name": "drop_table", "arguments": {"table_name": "temp_logs"}},
        )
        assert inv.status_code == 200
        approval_id = inv.json()["approval_id"]

        def _approve(_: int) -> int:
            resp = client.post(
                f"/approvals/{approval_id}/decide",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"decision": "APPROVED"},
            )
            return resp.status_code

        with ThreadPoolExecutor(max_workers=20) as pool:
            statuses = list(pool.map(_approve, range(20)))

    assert statuses.count(200) == 1
    assert statuses.count(409) == 19
