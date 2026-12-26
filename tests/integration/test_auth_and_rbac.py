"""Integration tests for auth, duplicate-register fix, RBAC, and audit CSV export."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.core.config import Settings
from app.db.session import init_db
from app.main import create_app


def _setup_app(tmp_path, monkeypatch) -> TestClient:
    db = str(tmp_path / "gw.db")
    sandbox_db = str(tmp_path / "sandbox.db")
    test_settings = Settings(db_path=db, sandbox_db_path=sandbox_db)
    monkeypatch.setattr("app.core.config.settings", test_settings)
    monkeypatch.setattr("app.db.session.settings", test_settings)
    init_db(db, sandbox_db)
    return TestClient(create_app())


def test_auth_register_rbac_and_audit_csv(tmp_path, monkeypatch):
    with _setup_app(tmp_path, monkeypatch) as client:
        bad_auth = client.post("/auth/token", json={"username": "admin-user", "password": "wrong-password"})
        assert bad_auth.status_code == 401

        # Registration enforces min password length (6), trims, and blocks CI duplicates
        short_pw = client.post("/auth/register", json={"username": "newdev", "password": "123", "role": "viewer"})
        assert short_pw.status_code == 422

        reg = client.post("/auth/register", json={"username": "newdev", "password": "secret123", "role": "viewer"})
        assert reg.status_code == 201
        dup = client.post("/auth/register", json={"username": "NewDev", "password": "secret123", "role": "viewer"})
        assert dup.status_code == 409

        admin_tok = client.post("/auth/token", json={"username": "admin-user", "password": "admin123"}).json()["access_token"]
        viewer_tok = reg.json()["access_token"]

        r_forbidden = client.put(
            "/policies/drop_table",
            headers={"Authorization": f"Bearer {viewer_tok}"},
            json={"risk_tier": "GREEN"},
        )
        assert r_forbidden.status_code == 403

        inv = client.post(
            "/mcp/invoke",
            json={"agent_id": "agent-alpha", "tool_name": "drop_table", "arguments": {"table_name": "temp_logs"}},
        )
        assert inv.status_code == 200
        assert inv.json()["status"] == "PENDING"
        approval_id = inv.json()["approval_id"]

        dec1 = client.post(
            f"/approvals/{approval_id}/decide",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"decision": "APPROVED"},
        )
        assert dec1.status_code == 200
        assert dec1.json()["status"] == "EXECUTED"

        dec2 = client.post(
            f"/approvals/{approval_id}/decide",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"decision": "APPROVED"},
        )
        assert dec2.status_code == 409

        csv_resp = client.get("/audit/export", headers={"Authorization": f"Bearer {viewer_tok}"})
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
