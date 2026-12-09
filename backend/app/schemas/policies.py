from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, field_validator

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


class PolicyCreate(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=2000)
    effective_from: date
    rules: list[RuleInput] = Field(default_factory=list, max_length=100)


class PolicyUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    status: Literal["draft", "published", "archived"] | None = None


class PolicyVersionCreate(StrictModel):
    summary: str = Field(min_length=1, max_length=2000)
    effective_from: date
    rules: list[RuleInput] = Field(default_factory=list, max_length=100)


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


class PolicyResponse(StrictModel):
    id: UUID
    name: str
    category: str
    status: str
    current_version_id: UUID | None
    created_at: datetime
    updated_at: datetime
    versions: list[PolicyVersionResponse] = Field(default_factory=list)