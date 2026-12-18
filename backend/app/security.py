"""Security controls: fail-closed risk classifier, strict Pydantic schemas, rate limiter, JWT & RBAC."""

import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from .config import settings
from .database import get_conn

RiskTier = Literal["GREEN", "YELLOW", "RED"]
Role = Literal["admin", "reviewer", "viewer"]

bearer_scheme = HTTPBearer(auto_error=False)


def classify_tool_risk(tool_name: str, db_path: Optional[str] = None) -> RiskTier:
    """Fail-closed risk lookup: unknown or unconfigured tools always default to RED."""
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT risk_tier FROM policies WHERE tool_name = ?",
            (tool_name,),
        ).fetchone()
    if not row:
        return "RED"
    tier = row["risk_tier"]
    return tier if tier in ("GREEN", "YELLOW", "RED") else "RED"


class SlidingWindowRateLimiter:
    """In-memory per-agent sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int = settings.rate_limit_max_requests,
        window_seconds: int = settings.rate_limit_window_seconds,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, agent_id: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._buckets[agent_id]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False, 0
        bucket.append(now)
        return True, self.max_requests - len(bucket)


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


TOOL_SCHEMAS: dict[str, type[BaseModel]] = {
    "read_pr_diff": ReadPrDiffInput,
    "post_pr_comment": PostPrCommentInput,
    "merge_pr": MergePrInput,
    "drop_table": DropTableInput,
}


def validate_tool_arguments(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Validate arguments against strict Pydantic schema if registered."""
    schema = TOOL_SCHEMAS.get(tool_name)
    if not schema:
        return arguments
    validated = schema.model_validate(arguments)
    return validated.model_dump()


def create_access_token(username: str, role: Role) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": username, "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict[str, Any]:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    return decode_access_token(credentials.credentials)


def require_role(*allowed_roles: Role):
    def _checker(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user.get("role") not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role permissions")
        return user

    return _checker
