from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from .common import StrictModel


class RuleInput(StrictModel):
    rule_code: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    rule_type: Literal["threshold", "required_evidence", "categorical", "informational"]
    rule_configuration: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=100, ge=0, le=10000)

    @field_validator("rule_configuration")
    @classmethod
    def validate_rule_configuration(cls, value: dict[str, Any]) -> dict[str, Any]:
        allowed = {"limit_amount", "currency", "required_evidence", "category"}
        if set(value) - allowed:
            raise ValueError("Rule configuration contains unsupported keys.")
        if "limit_amount" in value and (
            not isinstance(value["limit_amount"], (int, float)) or value["limit_amount"] < 0
        ):
            raise ValueError("limit_amount must be a non-negative number.")
        if "currency" in value and (
            not isinstance(value["currency"], str)
            or len(value["currency"]) != 3
            or not value["currency"].isalpha()
            or not value["currency"].isupper()
        ):
            raise ValueError("currency must be an uppercase three-letter code.")
        if "required_evidence" in value and (
            not isinstance(value["required_evidence"], list)
            or len(value["required_evidence"]) > 20
            or any(not isinstance(item, str) or len(item) > 160 for item in value["required_evidence"])
        ):
            raise ValueError("required_evidence must be a list of short text labels.")
        return value


class PolicyRuleAstValidationRequest(StrictModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    rule_configuration: dict[str, Any]


class PolicyRuleAstValidationFinding(StrictModel):
    code: str
    path: str
    message: str
    severity: Literal["error", "blocking"]


class PolicyRuleAstValidationResponse(StrictModel):
    state: Literal[
        "valid_draft",
        "blocked_missing_runtime_data",
        "ready_for_publication",
        "unsupported_legacy",
        "invalid",
    ]
    findings: list[PolicyRuleAstValidationFinding]
    publication_readiness: Literal["not_assessed"] = "not_assessed"
    executable: Literal[False] = False
    persisted: Literal[False] = False


class CanonicalPolicyRuleWriteRequest(StrictModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    rule_code: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    rule_configuration: dict[str, Any]
    priority: int = Field(default=100, ge=0, le=10000)


class CanonicalPolicyRuleResponse(StrictModel):
    id: UUID
    rule_code: str
    title: str
    description: str
    rule_format: Literal["canonical_ast"] = "canonical_ast"
    rule_kind: str | None
    rule_configuration: dict[str, Any]
    priority: int
    state: Literal[
        "valid_draft",
        "blocked_missing_runtime_data",
        "ready_for_publication",
        "unsupported_legacy",
        "invalid",
    ]
    findings: list[PolicyRuleAstValidationFinding]
    publication_readiness: Literal["not_assessed"] = "not_assessed"
    executable: Literal[False] = False
    persisted: Literal[True] = True


class PolicyCreate(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=2000)
    effective_from: date
    effective_until: date | None = None
    rules: list[RuleInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_effective_range(self) -> "PolicyCreate":
        if self.effective_until is not None and self.effective_until < self.effective_from:
            raise ValueError("effective_until cannot be before effective_from.")
        return self


class PolicyUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    status: Literal["draft", "review", "published", "superseded", "archived"] | None = None


class PolicyVersionCreate(StrictModel):
    summary: str = Field(min_length=1, max_length=2000)
    effective_from: date
    effective_until: date | None = None
    rules: list[RuleInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_effective_range(self) -> "PolicyVersionCreate":
        if self.effective_until is not None and self.effective_until < self.effective_from:
            raise ValueError("effective_until cannot be before effective_from.")
        return self


class RuleResponse(StrictModel):
    id: UUID
    rule_code: str
    title: str
    description: str
    rule_type: str
    rule_configuration: dict[str, Any]
    priority: int


class PolicyVersionResponse(StrictModel):
    id: UUID
    version_number: int
    effective_from: date
    effective_until: date | None
    summary: str
    status: str
    created_at: datetime
    rules: list[RuleResponse] = Field(default_factory=list)
    ast_rules: list[CanonicalPolicyRuleResponse] = Field(default_factory=list)


class PolicyResponse(StrictModel):
    id: UUID
    name: str
    category: str
    status: str
    current_version_id: UUID | None
    created_at: datetime
    updated_at: datetime
    versions: list[PolicyVersionResponse] = Field(default_factory=list)


class PolicyLifecycleTransitionRequest(StrictModel):
    action: Literal[
        "submit_review",
        "return_to_draft",
        "publish",
        "supersede",
        "withdraw",
        "restore_schedule",
        "archive",
        "emergency_withdraw",
    ]
    effective_from: date | None = None
    effective_until: date | None = None
    predecessor_version_id: UUID | None = None
    target_event_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=2000)


class PolicyLifecycleEventResponse(StrictModel):
    id: UUID
    event_sequence: int
    event_type: str
    event_batch_id: UUID | None
    effective_from: date | None
    effective_until: date | None
    target_version_id: UUID | None
    target_event_id: UUID | None
    reason: str | None
    emergency: bool
    previous_hash: str
    event_hash: str
    created_at: datetime


class PolicyEffectiveIntervalResponse(StrictModel):
    version_id: UUID
    scope_key: str
    effective_from: date
    effective_until: date | None
    source_event_ids: list[UUID]
    last_event_sequence: int
    history_hash: str