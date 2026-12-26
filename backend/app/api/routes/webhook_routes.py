"""Inbound signature-verified webhook receivers for GitHub and Slack."""

import asyncio
import json
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Header, HTTPException, Request, status

from ...core.events import event_bus
from ...integrations.github_client import verify_github_signature
from ...integrations.slack_client import verify_slack_signature
from ...mcp.server import execute_tool_action
from ...repositories.audit_repo import write_audit_log
from ...services.approval_service import (
    ApprovalConflictError,
    ApprovalExpiredError,
    ApprovalNotFoundError,
    resolve_approval_decision,
)
from ...services.pr_review_service import process_pr_review
from ...services.risk_service import classify_tool_risk

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/github")
async def github_webhook(
    request: Request,
    x_hub_signature_256: str = Header(default=""),
    x_github_event: str = Header(default="ping"),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_github_signature(raw_body, x_hub_signature_256):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid GitHub signature")

    payload = json.loads(raw_body.decode("utf-8"))
    repo = payload.get("repository", {}).get("full_name", "unknown/repo")
    pr_number = payload.get("pull_request", {}).get("number") or payload.get("issue", {}).get("number") or 1
    action = payload.get("action", "opened")
    tool_name = "merge_pr" if action == "closed" else "read_pr_diff"
    risk_tier = classify_tool_risk(tool_name)

    write_audit_log("github-webhook", f"github_{x_github_event}", "RECEIVED", {"repo": repo, "pr_number": pr_number, "action": action}, tool_name, risk_tier)
    await event_bus.publish("github_webhook", {"event": x_github_event, "repo": repo, "pr_number": pr_number, "action": action, "risk_tier": risk_tier})

    if x_github_event == "pull_request" and action in ("opened", "synchronize"):
        pr_url = payload.get("pull_request", {}).get("html_url")
        asyncio.create_task(process_pr_review(repo, int(pr_number), pr_url))

    return {"status": "accepted", "event": x_github_event, "risk_tier": risk_tier}


@router.post("/slack/actions")
async def slack_actions_webhook(
    request: Request,
    x_slack_request_timestamp: str = Header(default=""),
    x_slack_signature: str = Header(default=""),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_slack_signature(raw_body, x_slack_request_timestamp, x_slack_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Slack signature")

    form = parse_qs(raw_body.decode("utf-8"))
    payload = json.loads(form["payload"][0])
    action = payload["actions"][0]
    approval_id = action["value"]
    decision = "APPROVED" if action["action_id"] == "approve_action" else "REJECTED"
    actor = payload.get("user", {}).get("username", "slack-user")
    response_url = payload.get("response_url")

    try:
        resolved = await resolve_approval_decision(
            approval_id=approval_id,
            decision=decision,
            decided_by=f"slack:{actor}",
            executor=execute_tool_action,
            slack_response_url=response_url,
            channel_label="Slack",
        )
        return {"ok": True, "status": resolved["status"]}
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalExpiredError as exc:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=str(exc)) from exc
    except ApprovalConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval already processed ({exc.reason})",
        ) from exc
