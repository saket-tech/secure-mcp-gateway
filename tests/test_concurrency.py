"""Milestone 4 concurrency test: 20-thread race on HITL approval -> 1x 200, 19x 409."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import Settings
from app.database import init_db
from app.main import app


def test_20_thread_concurrent_approval_race(tmp_path, monkeypatch):
    db = str(tmp_path / "race.db")
    test_settings = Settings(db_path=db)
    monkeypatch.setattr("app.config.settings", test_settings)
    monkeypatch.setattr("app.database.settings", test_settings)
    init_db(db)

    client = TestClient(app)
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
