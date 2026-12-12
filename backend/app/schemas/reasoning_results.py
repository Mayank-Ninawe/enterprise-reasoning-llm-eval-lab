"""Immutable deterministic rule-evaluation and calculation DTOs."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field

from .reasoning_facts import FrozenSchema

RuleOutcome = Literal["satisfied", "violated", "unknown", "conflict", "not_applicable"]
OverallOutcome = Literal["eligible", "ineligible", "needs_review"]
CalculationStatus = Literal["calculated", "mismatch", "unknown", "invalid"]


class ConditionResult(FrozenSchema):
    outcome: RuleOutcome
    condition_kind: str
    fact_ids: tuple[UUID, ...] = ()
    evidence_ids: tuple[UUID, ...] = ()
    child_results: tuple[ConditionResult, ...] = ()
    reason_codes: tuple[str, ...] = ()


class RuleResult(FrozenSchema):
    rule_id: str
    rule_code: str
    policy_version_id: str
    clause_ids: tuple[str, ...] = ()
    kind: str
    outcome: RuleOutcome
    fact_ids: tuple[UUID, ...] = ()
    evidence_ids: tuple[UUID, ...] = ()
    child_results: tuple[ConditionResult, ...] = ()
    reason_codes: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    exception_active: bool = False
    target_rule_ids: tuple[str, ...] = ()
    details: tuple[tuple[str, str], ...] = ()


class CalculationOperand(FrozenSchema):
    operand_id: str
    amount: Decimal | None
    currency: str
    fact_id: UUID | None = None


class CalculationRequest(FrozenSchema):
    calculation_id: str
    operation: Literal["sum", "subtract", "minimum", "maximum", "reconcile"]
    operands: tuple[CalculationOperand, ...] = Field(min_length=1, max_length=50)
    result_currency: str
    rounding_authorized: bool = False
    rule_version: str


class CalculationResult(FrozenSchema):
    calculation_id: str
    operation: str
    status: CalculationStatus
    currency: str
    currency_registry_version: str
    scale: int | None = None
    quantum: str | None = None
    rounding_mode: str | None = None
    operand_values: tuple[tuple[str, str | None], ...] = ()
    unrounded_result: str | None = None
    quantized_result: str | None = None
    reason_codes: tuple[str, ...] = ()
    fact_ids: tuple[UUID, ...] = ()
    rule_version: str


class OutcomeResult(FrozenSchema):
    outcome: OverallOutcome
    reason_codes: tuple[str, ...] = ()
    rule_ids: tuple[str, ...] = ()
    calculation_ids: tuple[str, ...] = ()
