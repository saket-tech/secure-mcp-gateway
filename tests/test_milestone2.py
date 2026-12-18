"""Milestone 2 verification tests: HMAC webhooks, RBAC, and FastAPI HITL flow."""

import hashlib
import hmac
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.database import init_db
from app.main import app
from app.webhooks.github import verify_github_signature
from app.webhooks.slack import verify_slack_signature


def test_github_signature_verification():
    secret = "gh-secret"
    body = b'{"action":"opened","repository":{"full_name":"org/repo"}}'
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_github_signature(body, sig, secret) is True
    assert verify_github_signature(body, "sha256=deadbeef", secret) is False


def test_slack_signature_and_replay_guard():
    secret = "slack-secret"
    body = b"payload=%7B%7D"
    ts = str(int(time.time()))
    basestring = f"v0:{ts}:".encode() + body
    sig = "v0=" + hmac.new(secret.encode(), basestring, hashlib.sha256).hexdigest()
    assert verify_slack_signature(body, ts, sig, secret) is True

    old_ts = str(int(time.time()) - 600)
    old_base = f"v0:{old_ts}:".encode() + body
    old_sig = "v0=" + hmac.new(secret.encode(), old_base, hashlib.sha256).hexdigest()
    assert verify_slack_signature(body, old_ts, old_sig, secret) is False


def test_fastapi_hitl_rbac_and_audit_csv(tmp_path, monkeypatch):
    db = str(tmp_path / "gw.db")
    from app.config import Settings
    test_settings = Settings(db_path=db)
    monkeypatch.setattr("app.config.settings", test_settings)
    monkeypatch.setattr("app.database.settings", test_settings)
    init_db(db)

    client = TestClient(app)
    bad_auth = client.post("/auth/token", json={"username": "admin-user", "password": "wrong-password"})
    assert bad_auth.status_code == 401

    admin_tok = client.post("/auth/token", json={"username": "admin-user", "password": "admin123"}).json()["access_token"]
    viewer_tok = client.post("/auth/token", json={"username": "viewer-user", "password": "viewer123"}).json()["access_token"]

    # Viewer cannot update policy
    r_forbidden = client.put(
        "/policies/drop_table",
        headers={"Authorization": f"Bearer {viewer_tok}"},
        json={"risk_tier": "GREEN"},
    )
    assert r_forbidden.status_code == 403

    # RED tool creates PENDING approval
    inv = client.post(
        "/mcp/invoke",
        json={"agent_id": "agent-alpha", "tool_name": "drop_table", "arguments": {"table_name": "temp_logs"}},
    )
    assert inv.status_code == 200
    assert inv.json()["status"] == "PENDING"
    approval_id = inv.json()["approval_id"]

    # Admin approves -> EXECUTED
    dec1 = client.post(
        f"/approvals/{approval_id}/decide",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"decision": "APPROVED"},
    )
    assert dec1.status_code == 200
    assert dec1.json()["status"] == "EXECUTED"

    # Duplicate decision -> 409 Conflict
    dec2 = client.post(
        f"/approvals/{approval_id}/decide",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"decision": "APPROVED"},
    )
    assert dec2.status_code == 409

    # CSV export
    csv_resp = client.get("/audit/export", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
