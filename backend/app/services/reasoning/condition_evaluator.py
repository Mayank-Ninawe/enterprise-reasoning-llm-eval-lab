from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from uuid import UUID

from backend.app.schemas.policy_rule_ast import (
    FIELD_REGISTRY,
    SCHEMA_VERSION,
    AllCondition,
    AnyCondition,
    ComparisonCondition,
    Condition,
    ExistenceCondition,
    parse_rule_ast,
)
from backend.app.schemas.reasoning_facts import FactComparison, ReasoningFact
from backend.app.schemas.reasoning_results import ConditionResult, RuleOutcome
from backend.app.services.reasoning.fact_comparison import compare_facts


def _condition_outcome(matches: bool) -> RuleOutcome:
    return "satisfied" if matches else "violated"


def reduce_condition_results(
    kind: str,
    children: tuple[ConditionResult, ...] | list[ConditionResult],
) -> RuleOutcome:
    states = [child.outcome for child in children]
    if kind not in {"all", "any"} or not states:
        raise ValueError("Condition aggregates require `all`/`any` and at least one child.")
    if "conflict" in states:
        return "conflict"
    if kind == "all":
        if "violated" in states:
            return "violated"
        if "unknown" in states:
            return "unknown"
        if all(state == "not_applicable" for state in states):
            return "not_applicable"
        return "satisfied"
    if "satisfied" in states:
        return "satisfied"
    if "unknown" in states:
        return "unknown"
    if all(state == "not_applicable" for state in states):
        return "not_applicable"
    return "violated"


def _ids(facts: Iterable[ReasoningFact]) -> tuple[UUID, ...]:
    return tuple(sorted({fact.fact_id for fact in facts}, key=str))


def _evidence_ids(facts: Iterable[ReasoningFact]) -> tuple[UUID, ...]:
    return tuple(sorted({fact.document_id for fact in facts if fact.document_id}, key=str))


def resolve_fact_candidates(
    field: str,
    facts: Iterable[ReasoningFact],
    comparison: FactComparison | None = None,
) -> tuple[RuleOutcome, tuple[ReasoningFact, ...], tuple[str, ...]]:
    candidates = tuple(fact for fact in facts if fact.field == field)
    if not candidates:
        return "unknown", (), ("FACT_MISSING",)
    matching_cross_conflicts = tuple(
        conflict
        for conflict in (comparison or compare_facts(tuple(facts))).conflicts
        if conflict.cross_source and field in conflict.field.split("|")
    )
    same_field_conflicts = tuple(
        conflict
        for conflict in (comparison or compare_facts(tuple(facts))).conflicts
        if not conflict.cross_source and conflict.field == field
    )
    if matching_cross_conflicts or same_field_conflicts:
        return "conflict", candidates, tuple(
            sorted({item.reason_code for item in matching_cross_conflicts + same_field_conflicts})
        )
    definition = FIELD_REGISTRY.get(field)
    if definition is None:
        return "unknown", candidates, ("UNREGISTERED_FACT_FIELD",)
    usable = tuple(
        item
        for item in candidates
        if item.extraction_status == "extracted" and item.normalized_value is not None
    )
    if not usable:
        if any(item.extraction_status == "conflicting" for item in candidates):
            return "conflict", candidates, ("FACT_CANDIDATES_CONFLICT",)
        if any(item.extraction_status in {"invalid", "needs_review"} for item in candidates):
            return "unknown", candidates, ("FACT_NOT_USABLE",)
        return "unknown", candidates, ("FACT_MISSING",)
    if any(item.extraction_status in {"invalid", "needs_review"} for item in candidates):
        return "unknown", candidates, ("FACT_CANDIDATE_NEEDS_REVIEW",)
    normalized_values = {item.normalized_value for item in usable}
    if len(normalized_values) > 1:
        return "conflict", candidates, ("FACT_CANDIDATES_CONFLICT",)
    if definition.availability == "not_provided" and not all(
        item.source_type == "authoritative"
        and item.evidence_verification_status == "verified"
        for item in usable
    ):
        return "unknown", candidates, ("AUTHORITATIVE_FACT_REQUIRED",)
    if any(item.source_type == "document" for item in usable) and any(
        not item.document_id
        or not item.page_number
        or not item.source_quote
        or item.evidence_verification_status == "unsupported"
        for item in usable
        if item.source_type == "document"
    ):
        return "unknown", candidates, ("DOCUMENT_EVIDENCE_UNSUPPORTED",)
    return "satisfied", usable, ()


def _typed_value(field: str, value: str) -> object:
    definition = FIELD_REGISTRY[field]
    if definition.data_type == "decimal":
        return Decimal(value)
    if definition.data_type == "date":
        return date.fromisoformat(value)
    return value


def _comparison(
    node: ComparisonCondition,
    candidate: str,
) -> bool:
    actual = _typed_value(node.field, candidate)
    raw_values = node.value if isinstance(node.value, list) else [node.value]
    if FIELD_REGISTRY[node.field].data_type == "decimal":
        expected = [Decimal(value) for value in raw_values]
    elif FIELD_REGISTRY[node.field].data_type == "date":
        expected = [date.fromisoformat(value) for value in raw_values]
    else:
        expected = raw_values
    operator = node.operator
    if operator == "equals":
        return actual == expected[0]
    if operator == "not_equals":
        return actual != expected[0]
    if operator == "greater_than":
        return actual > expected[0]
    if operator == "greater_than_or_equal":
        return actual >= expected[0]
    if operator == "less_than":
        return actual < expected[0]
    if operator == "less_than_or_equal":
        return actual <= expected[0]
    if operator == "in":
        return actual in expected
    if operator == "not_in":
        return actual not in expected
    return False


def evaluate_condition(
    condition: Condition | dict,
    facts: tuple[ReasoningFact, ...] | list[ReasoningFact],
    *,
    comparison: FactComparison | None = None,
) -> ConditionResult:
    if isinstance(condition, dict):
        parsed = parse_rule_ast(
            {
                "schema_version": SCHEMA_VERSION,
                "rule": {"kind": "eligibility", "condition": condition},
                "applicability": None,
            }
        )
        condition = parsed.rule.condition
    fact_list = tuple(facts)
    if isinstance(condition, (AllCondition, AnyCondition)):
        children = tuple(
            evaluate_condition(child, fact_list, comparison=comparison)
            for child in condition.conditions
        )
        outcome = reduce_condition_results(condition.kind, children)
        return ConditionResult(
            outcome=outcome,
            condition_kind=condition.kind,
            fact_ids=tuple(sorted({fact_id for child in children for fact_id in child.fact_ids}, key=str)),
            evidence_ids=tuple(sorted({evidence_id for child in children for evidence_id in child.evidence_ids}, key=str)),
            child_results=children,
            reason_codes=tuple(sorted({code for child in children for code in child.reason_codes})),
        )

    field = condition.field
    raw_candidates = tuple(item for item in fact_list if item.field == field)
    if isinstance(condition, ExistenceCondition) and not raw_candidates:
        return ConditionResult(
            outcome=_condition_outcome(condition.operator == "missing"),
            condition_kind=condition.kind,
        )
    state, candidates, codes = resolve_fact_candidates(field, fact_list, comparison)
    if state != "satisfied":
        return ConditionResult(
            outcome=state,
            condition_kind=condition.kind,
            fact_ids=_ids(candidates),
            evidence_ids=_evidence_ids(candidates),
            reason_codes=codes,
        )
    if isinstance(condition, ExistenceCondition):
        return ConditionResult(
            outcome=_condition_outcome(condition.operator == "exists"),
            condition_kind=condition.kind,
            fact_ids=_ids(candidates),
            evidence_ids=_evidence_ids(candidates),
        )
    value = candidates[0].normalized_value
    if value is None:
        return ConditionResult(
            outcome="unknown",
            condition_kind=condition.kind,
            fact_ids=_ids(candidates),
            evidence_ids=_evidence_ids(candidates),
            reason_codes=("FACT_NOT_USABLE",),
        )
    try:
        matched = _comparison(condition, value)
    except (ValueError, ArithmeticError):
        return ConditionResult(
            outcome="unknown",
            condition_kind=condition.kind,
            fact_ids=_ids(candidates),
            evidence_ids=_evidence_ids(candidates),
            reason_codes=("FACT_NORMALIZATION_INVALID",),
        )
    return ConditionResult(
        outcome=_condition_outcome(matched),
        condition_kind=condition.kind,
        fact_ids=_ids(candidates),
        evidence_ids=_evidence_ids(candidates),
    )
