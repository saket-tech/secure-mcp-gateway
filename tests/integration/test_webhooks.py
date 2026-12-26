"""Integration tests for GitHub and Slack HMAC webhook verification."""

import hashlib
import hmac
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.integrations.github_client import verify_github_signature
from app.integrations.slack_client import verify_slack_signature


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
