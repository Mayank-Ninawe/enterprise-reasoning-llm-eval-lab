from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from .common import StrictModel


class ReasoningRunRequest(StrictModel):
    expected_case_version: int = Field(ge=1)


class ReasoningRunResponse(StrictModel):
    run_id: UUID
    status: Literal["queued", "running", "completed", "failed"]
    outcome: Literal["eligible", "ineligible", "needs_review"] | None = None
    reason_codes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    verification_state: Literal["passed", "failed", "unknown"] = "unknown"
    created_at: datetime


class PolicyCandidateResponse(StrictModel):
    policy_id: UUID
    version_id: UUID
    effective_from: str
    effective_until: str | None
    scope_key: str
    history_hash: str
    match_reasons: list[str]
    clauses: list[dict]


class PolicyCandidateCollection(StrictModel):
    candidates: list[PolicyCandidateResponse]
    missing_scope_facts: list[str] = Field(default_factory=list)
    conflict: bool = False
    reason_codes: list[str] = Field(default_factory=list)


class ReviewerActionRequest(StrictModel):
    action: Literal["accept", "reject", "request_information"]
    rationale: str = Field(min_length=1, max_length=2000)
