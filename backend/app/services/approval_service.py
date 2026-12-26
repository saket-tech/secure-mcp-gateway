"""Unified HITL approval orchestration shared by MCP tools, PR review, Web UI, and Slack."""

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Optional

from ..core.config import settings
from ..core.events import event_bus
from ..integrations.slack_client import send_slack_approval_card, update_slack_card_by_ts, update_slack_message
from ..repositories.approvals_repo import (
    create_approval,
    decide_approval_atomic,
    mark_approval_executed,
    set_slack_ts,
)
from ..repositories.audit_repo import write_audit_log


class ApprovalNotFoundError(Exception):
    pass


class ApprovalExpiredError(Exception):
    pass


class ApprovalConflictError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


async def create_pending_approval(
    agent_id: str,
    tool_name: str,
    risk_tier: str,
    arguments: dict[str, Any],
    source: str = "mcp",
    approval_id: Optional[str] = None,
    ttl_seconds: Optional[int] = None,
    summary: Optional[str] = None,
    pr_url: Optional[str] = None,
    urgent: bool = False,
    audit_event_type: str = "mcp_invoke",
) -> dict[str, Any]:
    """Single canonical creator for PENDING approvals, Slack Block Kit cards, audit logs, and SSE."""
    aid = approval_id or str(uuid.uuid4())
    effective_ttl = ttl_seconds if ttl_seconds is not None else settings.approval_ttl_seconds
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(seconds=effective_ttl)).isoformat()

    approval = create_approval(
        approval_id=aid,
        agent_id=agent_id,
        tool_name=tool_name,
        risk_tier=risk_tier,
        arguments=arguments,
        source=source,
        created_at=now.isoformat(),
        expires_at=expires_at,
    )

    slack_ts = await send_slack_approval_card(
        aid,
        agent_id,
        tool_name,
        risk_tier,
        arguments,
        summary=summary,
        pr_url=pr_url,
        urgent=urgent,
    )
    if slack_ts:
        set_slack_ts(aid, slack_ts)
        approval["slack_ts"] = slack_ts

    write_audit_log(
        agent_id,
        audit_event_type,
        "PENDING",
        {"approval_id": aid, "urgent": urgent, "ttl_seconds": effective_ttl},
        tool_name,
        risk_tier,
    )
    await event_bus.publish(
        "approval_created",
        {
            "id": aid,
            "agent_id": agent_id,
            "tool_name": tool_name,
            "risk_tier": risk_tier,
            "status": "PENDING",
            "expires_at": expires_at,
            "source": source,
            "urgent": urgent,
        },
    )
    return approval


async def resolve_approval_decision(
    approval_id: str,
    decision: str,
    decided_by: str,
    executor: Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]],
    slack_response_url: Optional[str] = None,
    channel_label: str = "Web UI",
) -> dict[str, Any]:
    """Atomically resolve a PENDING approval, run tool once if APPROVED, notify Slack/SSE/MCP."""
    ok, row, reason = decide_approval_atomic(approval_id, decision, decided_by)
    if not ok:
        if slack_response_url:
            await update_slack_message(slack_response_url, f"Action `{approval_id}` could not be processed ({reason}).")
        if reason == "not_found":
            raise ApprovalNotFoundError("Approval not found")
        if reason == "expired":
            event_bus.notify_approval_decision(approval_id, "EXPIRED", decided_by)
            await event_bus.publish("approval_updated", {"id": approval_id, "status": "EXPIRED"})
            raise ApprovalExpiredError("Approval expired")
        raise ApprovalConflictError(reason)

    assert row is not None
    result: Optional[dict[str, Any]] = None
    if decision == "APPROVED":
        args = json.loads(row["arguments_json"])
        result = await executor(row["tool_name"], args)
        mark_approval_executed(approval_id, result)
        row["status"] = "EXECUTED"
        write_audit_log(decided_by, "approval_executed", "EXECUTED", result, row["tool_name"], row["risk_tier"])
        status_text = f"APPROVED & EXECUTED `{row['tool_name']}` by {decided_by} ({channel_label})"
    else:
        write_audit_log(decided_by, "approval_rejected", "REJECTED", {"approval_id": approval_id}, row["tool_name"], row["risk_tier"])
        status_text = f"REJECTED `{row['tool_name']}` by {decided_by} ({channel_label})"

    if slack_response_url:
        await update_slack_message(slack_response_url, status_text)
    else:
        await update_slack_card_by_ts(row.get("slack_ts"), status_text)

    event_bus.notify_approval_decision(approval_id, decision, decided_by, result=result)
    await event_bus.publish("approval_updated", {"id": approval_id, "status": row["status"], "decided_by": decided_by})
    return {"status": row["status"], "approval": row, "result": result}
