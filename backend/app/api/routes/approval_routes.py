"""HITL approval queue routes."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from ...mcp.server import execute_tool_action
from ...repositories.approvals_repo import list_approvals
from ...schemas.approval_schemas import DecideRequest
from ...services.approval_service import (
    ApprovalConflictError,
    ApprovalExpiredError,
    ApprovalNotFoundError,
    resolve_approval_decision,
)
from ..deps import get_current_user, require_role

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("")
async def get_approvals(_: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    return list_approvals()


@router.post("/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    req: DecideRequest,
    user: dict[str, Any] = Depends(require_role("admin", "reviewer")),
) -> dict[str, Any]:
    try:
        resolved = await resolve_approval_decision(
            approval_id=approval_id,
            decision=req.decision,
            decided_by=user["sub"],
            executor=execute_tool_action,
            channel_label="Web UI",
        )
        return {"status": resolved["status"], "approval": resolved["approval"]}
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalExpiredError as exc:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=str(exc)) from exc
    except ApprovalConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval already processed ({exc.reason})",
        ) from exc
