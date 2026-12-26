"""Fail-closed risk classification and strict Pydantic input validation."""

from typing import Any, Optional

from pydantic import BaseModel

from ..repositories.policies_repo import get_tool_risk_tier
from ..schemas.approval_schemas import RiskTier
from ..schemas.mcp_schemas import DropTableInput, MergePrInput, PostPrCommentInput, ReadPrDiffInput

TOOL_SCHEMAS: dict[str, type[BaseModel]] = {
    "read_pr_diff": ReadPrDiffInput,
    "post_pr_comment": PostPrCommentInput,
    "merge_pr": MergePrInput,
    "drop_table": DropTableInput,
}


def classify_tool_risk(tool_name: str, db_path: Optional[str] = None) -> RiskTier:
    """Fail-closed risk lookup: unknown or unconfigured tools always default to RED."""
    tier = get_tool_risk_tier(tool_name, db_path=db_path)
    return tier if tier in ("GREEN", "YELLOW", "RED") else "RED"


def validate_tool_arguments(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Validate arguments against strict Pydantic schema if registered."""
    schema = TOOL_SCHEMAS.get(tool_name)
    if not schema:
        return arguments
    validated = schema.model_validate(arguments)
    return validated.model_dump()
