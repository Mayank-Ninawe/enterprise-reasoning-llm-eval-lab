from __future__ import annotations

from collections.abc import Iterable

from backend.app.schemas.reasoning_facts import EvaluationContext, FactComparison
from backend.app.schemas.reasoning_results import (
    CalculationResult,
    OutcomeResult,
    RuleResult,
)


def reduce_outcome(
    rule_results: Iterable[RuleResult],
    *,
    calculations: Iterable[CalculationResult] = (),
    verification_passed: bool | None = None,
    policy_selection_unique: bool = True,
    fact_comparison: FactComparison | None = None,
    context: EvaluationContext | None = None,
) -> OutcomeResult:
    """Reduce only deterministic results; any material uncertainty abstains."""
    rules = tuple(rule_results)
    calculations = tuple(calculations)
    reasons: set[str] = set()
    if not rules:
        reasons.add("NO_EVALUATED_RULES")
    if not policy_selection_unique:
        reasons.add("POLICY_SELECTION_NOT_UNIQUE")
    if fact_comparison and fact_comparison.conflicts:
        reasons.update(conflict.reason_code for conflict in fact_comparison.conflicts)
    if any(result.outcome in {"unknown", "conflict"} for result in rules):
        reasons.update(
            code
            for result in rules
            if result.outcome in {"unknown", "conflict"}
            for code in result.reason_codes
        )
        if any(
            result.outcome in {"unknown", "conflict"} and not result.reason_codes
            for result in rules
        ):
            reasons.add("RULE_RESULT_UNRESOLVED")
    if any(result.status != "calculated" for result in calculations):
        reasons.update(
            code
            for result in calculations
            if result.status != "calculated"
            for code in result.reason_codes
        )
        if not reasons:
            reasons.add("CALCULATION_NOT_VERIFIED")
    if verification_passed is not True:
        reasons.add(
            "INDEPENDENT_VERIFICATION_FAILED"
            if verification_passed is False
            else "INDEPENDENT_VERIFICATION_REQUIRED"
        )
    if context is not None:
        pending = {
            "queued": "DOCUMENT_EXTRACTION_PENDING",
            "processing": "DOCUMENT_EXTRACTION_PENDING",
            "retry_wait": "DOCUMENT_EXTRACTION_PENDING",
            "failed": "DOCUMENT_EXTRACTION_FAILED",
            "partial": "DOCUMENT_EXTRACTION_PARTIAL",
            "missing": "DOCUMENT_EXTRACTION_MISSING",
        }
        reasons.update(
            pending[item.extraction_status]
            for item in context.documents
            if item.extraction_status in pending
        )

    rule_ids = tuple(sorted(result.rule_id for result in rules))
    calculation_ids = tuple(sorted(result.calculation_id for result in calculations))
    if reasons:
        return OutcomeResult(
            outcome="needs_review",
            reason_codes=tuple(sorted(reasons)),
            rule_ids=rule_ids,
            calculation_ids=calculation_ids,
        )
    if all(result.outcome == "not_applicable" for result in rules):
        return OutcomeResult(
            outcome="needs_review",
            reason_codes=("NO_APPLICABLE_RULES",),
            rule_ids=rule_ids,
            calculation_ids=calculation_ids,
        )
    if any(result.outcome == "violated" for result in rules):
        return OutcomeResult(
            outcome="ineligible",
            reason_codes=tuple(sorted({
                code
                for result in rules
                if result.outcome == "violated"
                for code in (result.reason_codes or ("APPLICABLE_RULE_VIOLATED",))
            })),
            rule_ids=rule_ids,
            calculation_ids=calculation_ids,
        )
    if all(result.outcome in {"satisfied", "not_applicable"} for result in rules):
        return OutcomeResult(
            outcome="eligible",
            reason_codes=(),
            rule_ids=rule_ids,
            calculation_ids=calculation_ids,
        )
    return OutcomeResult(
        outcome="needs_review",
        reason_codes=("OUTCOME_NOT_DETERMINISTIC",),
        rule_ids=rule_ids,
        calculation_ids=calculation_ids,
    )
