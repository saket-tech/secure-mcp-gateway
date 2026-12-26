"""Approval and policy management Pydantic schemas."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict

RiskTier = Literal["GREEN", "YELLOW", "RED"]


class DecideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVED", "REJECTED"]


class PolicyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    risk_tier: RiskTier
    description: Optional[str] = None
