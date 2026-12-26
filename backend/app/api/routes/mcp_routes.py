"""Legacy REST compatibility route delegating directly to the unified MCP server."""

from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import ValidationError

from ...core.events import event_bus
from ...mcp.server import RateLimitExceededError, govern_and_execute
from ...repositories.audit_repo import write_audit_log
from ...schemas.mcp_schemas import InvokeRequest

router = APIRouter(tags=["mcp-rest-compat"])


@router.post("/mcp/invoke", deprecated=True)
async def invoke_mcp_tool(req: InvokeRequest) -> dict[str, Any]:
    """Deprecated REST bridge for the Playground UI; delegates to unified MCP governance."""
    try:
        return await govern_and_execute(
            agent_id=req.agent_id,
            tool_name=req.tool_name,
            arguments=req.arguments,
            source=req.source,
            wait_for_approval=False,
        )
    except RateLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except ValidationError as exc:
        write_audit_log(req.agent_id, "validation_error", "BLOCKED", {"errors": exc.errors()}, req.tool_name, "RED")
        await event_bus.publish("validation_error", {"agent_id": req.agent_id, "tool_name": req.tool_name})
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors()) from exc
