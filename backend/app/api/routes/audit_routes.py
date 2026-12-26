"""Audit log listing and CSV export routes."""

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ...repositories.audit_repo import export_audit_csv_string, list_audit_logs
from ..deps import get_current_user

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
async def get_audit_logs(_: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    return list_audit_logs()


@router.get("/export")
async def export_audit_csv(_: dict[str, Any] = Depends(get_current_user)) -> StreamingResponse:
    csv_body = export_audit_csv_string()
    return StreamingResponse(
        iter([csv_body]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit_logs.csv"},
    )
