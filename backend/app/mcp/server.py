"""Unified MCP server (@mcp.tool() definitions + governed execution + ASGI transports)."""

from typing import Any, Literal, Optional

try:
    from mcp.server.mcpserver import Context, MCPServer
except ImportError:
    from mcp.server.fastmcp import Context
    from mcp.server.fastmcp import FastMCP as MCPServer

from mcp.server.transport_security import TransportSecuritySettings

from ..core.events import event_bus
from ..db.session import drop_sandbox_table
from ..integrations.github_client import fetch_github_pr_diff, merge_github_pr, post_github_pr_comment
from ..repositories.audit_repo import write_audit_log
from ..services.approval_service import create_pending_approval
from ..services.rate_limit_service import rate_limiter
from ..services.risk_service import classify_tool_risk, validate_tool_arguments

mcp = MCPServer("Secure-MCP-Governance-Gateway")


async def execute_tool_action(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Single canonical implementation of real tool I/O after governance checks pass."""
    if tool_name == "read_pr_diff":
        gh = await fetch_github_pr_diff(arguments["repo"], arguments["pr_number"])
        return {"executed": True, "tool": tool_name, "github": gh}
    if tool_name == "post_pr_comment":
        gh = await post_github_pr_comment(arguments["repo"], arguments["pr_number"], arguments["body"])
        return {"executed": True, "tool": tool_name, "github": gh}
    if tool_name == "merge_pr":
        gh = await merge_github_pr(
            arguments["repo"],
            arguments["pr_number"],
            arguments.get("merge_method", "squash"),
        )
        return {"executed": True, "tool": tool_name, "github": gh}
    if tool_name == "drop_table":
        db_res = drop_sandbox_table(arguments["table_name"])
        return {"executed": True, "tool": tool_name, "sandbox_db": db_res}
    return {"executed": True, "tool": tool_name, "arguments": arguments}


class RateLimitExceededError(Exception):
    pass


async def govern_and_execute(
    agent_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    source: str = "mcp",
    wait_for_approval: bool = True,
    ctx: Optional[Context] = None,
) -> dict[str, Any]:
    """Unified governance pipeline shared by @mcp.tool() handlers and REST compatibility."""
    allowed, remaining = rate_limiter.allow(agent_id)
    if not allowed:
        write_audit_log(agent_id, "rate_limit", "BLOCKED", {"reason": "429"}, tool_name, "RED")
        await event_bus.publish("rate_limited", {"agent_id": agent_id, "tool_name": tool_name})
        raise RateLimitExceededError("Agent rate limit exceeded")

    validated_args = validate_tool_arguments(tool_name, arguments)
    risk_tier = classify_tool_risk(tool_name)

    if risk_tier in ("GREEN", "YELLOW"):
        result = await execute_tool_action(tool_name, validated_args)
        write_audit_log(agent_id, "mcp_invoke", "EXECUTED", result, tool_name, risk_tier)
        await event_bus.publish("tool_executed", {"agent_id": agent_id, "tool_name": tool_name, "risk_tier": risk_tier})
        return {"status": "EXECUTED", "risk_tier": risk_tier, "remaining_quota": remaining, "result": result}

    if wait_for_approval:
        approval_id_holder: list[str] = []
        # Register waiter before publishing approval so fast decisions never miss
        import uuid
        pre_id = str(uuid.uuid4())
        event_bus.register_approval_waiter(pre_id)
        approval = await create_pending_approval(
            agent_id=agent_id,
            tool_name=tool_name,
            risk_tier=risk_tier,
            arguments=validated_args,
            source=source,
            approval_id=pre_id,
        )
        approval_id_holder.append(approval["id"])
        if ctx is not None:
            try:
                await ctx.info(f"[{risk_tier}] Awaiting HITL approval {approval['id']} for {tool_name}")
            except Exception:
                pass
        from ..core.config import settings
        resolution = await event_bus.wait_for_approval(approval["id"], timeout_seconds=settings.approval_ttl_seconds)
        decision = (resolution or {}).get("decision", "EXPIRED")
        if decision == "APPROVED":
            return {
                "status": "EXECUTED",
                "risk_tier": risk_tier,
                "approval_id": approval["id"],
                "decided_by": resolution.get("decided_by"),
                "result": resolution.get("result"),
            }
        return {
            "status": decision,
            "risk_tier": risk_tier,
            "approval_id": approval["id"],
            "decided_by": (resolution or {}).get("decided_by"),
        }

    approval = await create_pending_approval(
        agent_id=agent_id,
        tool_name=tool_name,
        risk_tier=risk_tier,
        arguments=validated_args,
        source=source,
    )
    return {
        "status": "PENDING",
        "risk_tier": risk_tier,
        "approval_id": approval["id"],
        "expires_at": approval["expires_at"],
    }


@mcp.tool()
async def read_pr_diff(repo: str, pr_number: int, agent_id: str = "mcp-client", ctx: Context = None) -> dict[str, Any]:
    """Read-only PR diff inspection (GREEN by default)."""
    return await govern_and_execute(
        agent_id=agent_id,
        tool_name="read_pr_diff",
        arguments={"repo": repo, "pr_number": pr_number},
        source="mcp-protocol",
        wait_for_approval=True,
        ctx=ctx,
    )


@mcp.tool()
async def post_pr_comment(repo: str, pr_number: int, body: str, agent_id: str = "mcp-client", ctx: Context = None) -> dict[str, Any]:
    """Post a comment on a GitHub PR (YELLOW by default)."""
    return await govern_and_execute(
        agent_id=agent_id,
        tool_name="post_pr_comment",
        arguments={"repo": repo, "pr_number": pr_number, "body": body},
        source="mcp-protocol",
        wait_for_approval=True,
        ctx=ctx,
    )


@mcp.tool()
async def merge_pr(
    repo: str,
    pr_number: int,
    merge_method: Literal["merge", "squash", "rebase"] = "squash",
    agent_id: str = "mcp-client",
    ctx: Context = None,
) -> dict[str, Any]:
    """Merge a GitHub PR into protected branch (RED — blocks for live HITL approval)."""
    return await govern_and_execute(
        agent_id=agent_id,
        tool_name="merge_pr",
        arguments={"repo": repo, "pr_number": pr_number, "merge_method": merge_method},
        source="mcp-protocol",
        wait_for_approval=True,
        ctx=ctx,
    )


@mcp.tool()
async def drop_table(table_name: str, agent_id: str = "mcp-client", ctx: Context = None) -> dict[str, Any]:
    """Drop a table in the isolated sandbox database (RED — blocks for live HITL approval)."""
    return await govern_and_execute(
        agent_id=agent_id,
        tool_name="drop_table",
        arguments={"table_name": table_name},
        source="mcp-protocol",
        wait_for_approval=True,
        ctx=ctx,
    )


def build_mcp_transports():
    """Return configured ASGI apps for Streamable HTTP (/mcp) and SSE (/mcp-sse)."""
    ts = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    http_app = mcp.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        transport_security=ts,
    )
    sse_app = mcp.sse_app(
        sse_path="/sse",
        message_path="/messages/",
        transport_security=ts,
    )
    return http_app, sse_app
