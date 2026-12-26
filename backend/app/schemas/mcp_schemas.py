"""MCP tool input schemas and invocation payloads."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class InvokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: str = Field(..., min_length=1)
    tool_name: str = Field(..., min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)
    source: str = "mcp"


class ReadPrDiffInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo: str = Field(..., min_length=3, pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    pr_number: int = Field(..., gt=0)


class PostPrCommentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo: str = Field(..., min_length=3, pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    pr_number: int = Field(..., gt=0)
    body: str = Field(..., min_length=1, max_length=4000)


class MergePrInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo: str = Field(..., min_length=3, pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    pr_number: int = Field(..., gt=0)
    merge_method: Literal["merge", "squash", "rebase"] = "squash"


class DropTableInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    table_name: str = Field(..., min_length=1, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
