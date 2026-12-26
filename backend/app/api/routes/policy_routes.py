"""Dynamic risk-tier policy management routes."""

from typing import Any

from fastapi import APIRouter, Depends

from ...core.events import event_bus
from ...repositories.audit_repo import write_audit_log
from ...repositories.policies_repo import list_policies, upsert_policy
from ...schemas.approval_schemas import PolicyUpdateRequest
from ..deps import get_current_user, require_role

router = APIRouter(prefix="/policies", tags=["policies"])


@router.get("")
async def get_policies(_: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    return list_policies()


@router.put("/{tool_name}")
async def update_policy(
    tool_name: str,
    req: PolicyUpdateRequest,
    user: dict[str, Any] = Depends(require_role("admin")),
) -> dict[str, Any]:
    updated = upsert_policy(tool_name, req.risk_tier, req.description)
    write_audit_log(user["sub"], "policy_updated", "EXECUTED", {"risk_tier": req.risk_tier}, tool_name, req.risk_tier)
    await event_bus.publish("policy_updated", {"tool_name": tool_name, "risk_tier": req.risk_tier})
    return updated
