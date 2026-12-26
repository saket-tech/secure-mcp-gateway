"""Slack Block Kit client and X-Slack-Signature verification."""

import hashlib
import hmac
import json
import time
from typing import Any, Optional

import httpx

from ..core.config import settings


def verify_slack_signature(
    raw_body: bytes,
    timestamp_header: str,
    signature_header: str,
    secret: str = "",
    max_age_seconds: int = 300,
) -> bool:
    """Verify Slack X-Slack-Signature with 5-minute anti-replay window."""
    effective_secret = secret or settings.slack_signing_secret
    if not effective_secret or not timestamp_header or not signature_header:
        return False
    try:
        ts = int(timestamp_header)
    except ValueError:
        return False
    if abs(time.time() - ts) > max_age_seconds:
        return False

    basestring = f"v0:{timestamp_header}:".encode("utf-8") + raw_body
    expected = "v0=" + hmac.new(effective_secret.encode("utf-8"), basestring, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


async def send_slack_approval_card(
    approval_id: str,
    agent_id: str,
    tool_name: str,
    risk_tier: str,
    arguments: dict[str, Any],
    summary: Optional[str] = None,
    pr_url: Optional[str] = None,
    urgent: bool = False,
) -> Optional[str]:
    """Post an interactive Block Kit approval card to Slack; returns message ts if sent."""
    if not settings.slack_bot_token or not settings.slack_channel_id:
        return None

    prefix = "[URGENT] " if urgent else ""
    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": f"{prefix}[{risk_tier}] Approval Required: {tool_name}"},
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Agent:*\n`{agent_id}`"},
                {"type": "mrkdwn", "text": f"*Approval ID:*\n`{approval_id}`"},
            ],
        },
    ]
    if summary:
        link_line = f"\n<{pr_url}|View Pull Request on GitHub>" if pr_url else ""
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"*AI Summary & Recommendation:*\n{summary}{link_line}"}})
    blocks.extend([
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Arguments:*\n```{json.dumps(arguments, indent=2)}```"},
        },
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "Approve"},
                    "style": "primary",
                    "action_id": "approve_action",
                    "value": approval_id,
                },
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "Reject"},
                    "style": "danger",
                    "action_id": "reject_action",
                    "value": approval_id,
                },
            ],
        },
    ])
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.post(
                "https://slack.com/api/chat.postMessage",
                headers={"Authorization": f"Bearer {settings.slack_bot_token}"},
                json={"channel": settings.slack_channel_id, "text": f"Approval required for {tool_name}", "blocks": blocks},
            )
            data = resp.json()
            return data.get("ts") if data.get("ok") else None
    except Exception:
        return None


async def update_slack_message(response_url: Optional[str], status_text: str) -> None:
    if not response_url:
        return
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            await client.post(response_url, json={"replace_original": True, "text": status_text})
    except Exception:
        pass


async def update_slack_card_by_ts(slack_ts: Optional[str], status_text: str) -> None:
    """Update an existing Slack Block Kit message when decided from the Web UI."""
    if not slack_ts or not settings.slack_bot_token or not settings.slack_channel_id:
        return
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            await client.post(
                "https://slack.com/api/chat.update",
                headers={"Authorization": f"Bearer {settings.slack_bot_token}"},
                json={"channel": settings.slack_channel_id, "ts": slack_ts, "text": status_text, "blocks": []},
            )
    except Exception:
        pass
