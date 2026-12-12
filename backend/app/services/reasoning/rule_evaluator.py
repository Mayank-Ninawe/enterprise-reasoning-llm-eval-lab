from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from backend.app.schemas.policy_rule_ast import (
    FIELD_REGISTRY,
    ApprovalRequirementRule,
    CategoryRestrictionRule,
    CurrencyRestrictionRule,
    EffectiveDateRestrictionRule,
    EligibilityRule,
    ExceptionRule,
    GeographicScopeRule,
    PeriodCapRule,
    PolicyRuleAst,
    RequiredEvidenceRule,
    RoleScopeRule,
    RuleValidationStatus,
    TransactionCapRule,
    validate_currency_code,
    validate_decimal_value,
    validate_rule_configuration,
)
from backend.app.schemas.reasoning_facts import (
    EvaluationContext,
    FactComparison,
    ReasoningFact,
)
from backend.app.schemas.reasoning_results import (
    ConditionResult,
    RuleOutcome,
    RuleResult,
)
from backend.app.services.reasoning.condition_evaluator import (
    evaluate_condition,
    resolve_fact_candidates,
)
from backend.app.services.reasoning.fact_comparison import compare_facts


def _result(
    rule_id: str,
    rule_code: str,
    policy_version_id: str,
    kind: str,
    outcome: RuleOutcome,
    *,
    clause_ids: tuple[str, ...] = (),
    child_results: tuple[ConditionResult, ...] = (),
    fact_ids: tuple[UUID, ...] = (),
    evidence_ids: tuple[UUID, ...] = (),
    reason_codes: tuple[str, ...] = (),
    warnings: tuple[str, ...] = (),
    exception_active: bool = False,
    target_rule_ids: tuple[str, ...] = (),
    details: tuple[tuple[str, str], ...] = (),
) -> RuleResult:
    return RuleResult(
        rule_id=rule_id,
        rule_code=rule_code,
        policy_version_id=policy_version_id,
        clause_ids=clause_ids,
        kind=kind,
        outcome=outcome,
        fact_ids=tuple(sorted(set(fact_ids), key=str)),
        evidence_ids=tuple(sorted(set(evidence_ids), key=str)),
        child_results=child_results,
        reason_codes=tuple(sorted(set(reason_codes))),
        warnings=tuple(sorted(set(warnings))),
        exception_active=exception_active,
        target_rule_ids=target_rule_ids,
        details=details,
    )


def _condition_result(
    rule_id: str,
    rule_code: str,
    policy_version_id: str,
    kind: str,
    condition: Any,
    facts: tuple[ReasoningFact, ...],
    comparison: FactComparison,
    *,
    clause_ids: tuple[str, ...],
    reason_prefix: str | None = None,
) -> RuleResult:
    checked = evaluate_condition(condition, facts, comparison=comparison)
    codes = tuple(f"{reason_prefix}_{code}" for code in checked.reason_codes) if reason_prefix else checked.reason_codes
    return _result(
        rule_id,
        rule_code,
        policy_version_id,
        kind,
        checked.outcome,
        clause_ids=clause_ids,
        child_results=(checked,),
        fact_ids=checked.fact_ids,
        evidence_ids=checked.evidence_ids,
        reason_codes=codes,
    )


def _resolved(
    field: str,
    facts: tuple[ReasoningFact, ...],
    comparison: FactComparison,
) -> tuple[RuleOutcome, tuple[ReasoningFact, ...], tuple[str, ...], str | None]:
    state, candidates, codes = resolve_fact_candidates(field, facts, comparison)
    value = candidates[0].normalized_value if state == "satisfied" and candidates else None
    return state, candidates, codes, value


def _applicable_date(
    facts: tuple[ReasoningFact, ...],
    comparison: FactComparison,
) -> tuple[RuleOutcome, tuple[ReasoningFact, ...], date | None, tuple[str, ...]]:
    state, candidates, codes, value = _resolved("claim.expense_date", facts, comparison)
    if state != "satisfied" or value is None:
        return state, candidates, None, codes
    try:
        expense_date = date.fromisoformat(value)
    except ValueError:
        return "unknown", candidates, None, ("INVALID_EXPENSE_DATE",)
    return "satisfied", candidates, expense_date, ()


def _money_comparison(actual: Decimal, limit: Decimal, operator: str) -> bool:
    return {
        "equals": actual == limit,
        "not_equals": actual != limit,
        "greater_than": actual > limit,
        "greater_than_or_equal": actual >= limit,
        "less_than": actual < limit,
        "less_than_or_equal": actual <= limit,
    }[operator]


def _evaluate_body(
    rule: Any,
    *,
    rule_id: str,
    rule_code: str,
    policy_version_id: str,
    clause_ids: tuple[str, ...],
    facts: tuple[ReasoningFact, ...],
    context: EvaluationContext,
    comparison: FactComparison,
) -> RuleResult:
    kind = rule.kind
    if isinstance(rule, EligibilityRule):
        return _condition_result(
            rule_id, rule_code, policy_version_id, kind, rule.condition,
            facts, comparison, clause_ids=clause_ids,
        )
    if isinstance(rule, CategoryRestrictionRule):
        state, candidates, codes, value = _resolved("claim.category", facts, comparison)
        if state != "satisfied":
            outcome, reasons = state, codes
        else:
            outcome = "satisfied" if value in rule.allowed_categories else "violated"
            reasons = () if outcome == "satisfied" else ("CATEGORY_NOT_ALLOWED",)
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids, fact_ids=tuple(item.fact_id for item in candidates),
            evidence_ids=tuple(item.document_id for item in candidates if item.document_id),
            reason_codes=reasons,
        )
    if isinstance(rule, TransactionCapRule):
        definition = FIELD_REGISTRY[rule.amount_field]
        state, amount_facts, codes, amount_value = _resolved(rule.amount_field, facts, comparison)
        currency_state, currency_facts, currency_codes, currency_value = _resolved(
            definition.currency_field or "", facts, comparison
        )
        all_facts = amount_facts + currency_facts
        if state == "conflict" or currency_state == "conflict":
            outcome, reasons = "conflict", codes + currency_codes
        elif state != "satisfied" or currency_state != "satisfied":
            outcome, reasons = "unknown", codes + currency_codes
        elif currency_value != rule.currency:
            outcome, reasons = "unknown", ("CURRENCY_MISMATCH_NO_CONVERSION",)
        else:
            try:
                amount = validate_decimal_value(amount_value, currency=rule.currency)
                limit = validate_decimal_value(rule.limit, currency=rule.currency)
                matched = _money_comparison(amount, limit, rule.operator)
            except (TypeError, ValueError):
                matched = None
            if matched is None:
                outcome, reasons = "unknown", ("UNSUPPORTED_MONETARY_INPUT",)
            else:
                outcome = "satisfied" if matched else "violated"
                reasons = () if matched else ("TRANSACTION_CAP_EXCEEDED",)
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids,
            fact_ids=tuple(item.fact_id for item in all_facts),
            evidence_ids=tuple(item.document_id for item in all_facts if item.document_id),
            reason_codes=reasons,
            details=(("currency", rule.currency), ("limit", rule.limit)),
        )
    if isinstance(rule, PeriodCapRule):
        state, employee_facts, employee_codes, employee_id = _resolved(
            rule.employee_field, facts, comparison
        )
        date_state, date_facts, expense_date, date_codes = _applicable_date(facts, comparison)
        if state == "conflict" or date_state == "conflict":
            return _result(
                rule_id, rule_code, policy_version_id, kind, "conflict",
                clause_ids=clause_ids,
                fact_ids=tuple(item.fact_id for item in (*employee_facts, *date_facts)),
                reason_codes=employee_codes + date_codes,
            )
        if (
            state != "satisfied" or not employee_id
            or date_state != "satisfied" or expense_date is None
            or not context.period_data_complete
        ):
            return _result(
                rule_id, rule_code, policy_version_id, kind, "unknown",
                clause_ids=clause_ids,
                fact_ids=tuple(item.fact_id for item in (*employee_facts, *date_facts)),
                reason_codes=employee_codes + date_codes + ("PERIOD_DATA_INCOMPLETE_OR_EMPLOYEE_UNKNOWN",),
            )
        period_expenses = tuple(
            item for item in context.period_expenses
            if item.expense_date.year == expense_date.year
            and item.expense_date.month == expense_date.month
            and item.employee_id == employee_id
        )
        claim_amount_ids = {
            item.fact_id for item in facts
            if item.field == rule.amount_field and item.source_type == "claim"
        }
        if (
            not period_expenses
            or not any(item.fact_id in claim_amount_ids for item in period_expenses)
            or any(
            item.source_type != "authoritative"
            or item.evidence_verification_status != "verified"
            for item in period_expenses
            )
            or any(
                identity.effective_start and expense_date < identity.effective_start
                or identity.effective_end and expense_date > identity.effective_end
                for identity in employee_facts
            )
        ):
            return _result(
                rule_id, rule_code, policy_version_id, kind, "unknown",
                clause_ids=clause_ids,
                fact_ids=tuple(item.fact_id for item in (*employee_facts, *date_facts, *period_expenses)),
                reason_codes=("PERIOD_DATA_NOT_AUTHORITATIVE_OR_INCOMPLETE",),
            )
        if any(item.currency != rule.currency for item in period_expenses):
            return _result(
                rule_id, rule_code, policy_version_id, kind, "unknown",
                clause_ids=clause_ids,
                fact_ids=tuple(item.fact_id for item in (*employee_facts, *date_facts, *period_expenses)),
                reason_codes=("CURRENCY_MISMATCH_NO_CONVERSION",),
            )
        try:
            values = [
                validate_decimal_value(format(item.amount, "f"), currency=rule.currency)
                for item in period_expenses
            ]
            total = sum(values, Decimal(0))
            limit = validate_decimal_value(rule.limit, currency=rule.currency)
        except (ValueError, TypeError):
            return _result(
                rule_id, rule_code, policy_version_id, kind, "unknown",
                clause_ids=clause_ids,
                reason_codes=("UNSUPPORTED_MONETARY_INPUT",),
            )
        outcome = "satisfied" if total <= limit else "violated"
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids,
            fact_ids=tuple(item.fact_id for item in (*employee_facts, *date_facts, *period_expenses)),
            reason_codes=() if outcome == "satisfied" else ("PERIOD_CAP_EXCEEDED",),
            details=(("currency", rule.currency), ("limit", rule.limit), ("total", format(total, "f"))),
        )
    if isinstance(rule, CurrencyRestrictionRule):
        state, candidates, codes, value = _resolved("claim.currency", facts, comparison)
        if state != "satisfied":
            outcome, reasons = state, codes
        else:
            try:
                validate_currency_code(value)
            except ValueError:
                outcome, reasons = "unknown", ("UNSUPPORTED_CURRENCY",)
            else:
                outcome = "satisfied" if value in rule.allowed else "violated"
                reasons = () if outcome == "satisfied" else ("CURRENCY_NOT_ALLOWED",)
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids,
            fact_ids=tuple(item.fact_id for item in candidates),
            reason_codes=reasons,
        )
    if isinstance(rule, RoleScopeRule):
        state, date_facts, expense_date, date_codes = _applicable_date(facts, comparison)
        role_facts: tuple[ReasoningFact, ...] = ()
        values: set[str] = set()
        role_codes: tuple[str, ...] = ()
        role_states: list[RuleOutcome] = []
        for field in ("employee.role", "employee.grade"):
            field_state, candidates, codes, value = _resolved(field, facts, comparison)
            role_states.append(field_state)
            role_facts += candidates
            role_codes += codes
            if value is not None:
                for fact in candidates:
                    if fact.normalized_value:
                        values.add(fact.normalized_value)
        if "conflict" in role_states or state == "conflict":
            outcome, reasons = "conflict", role_codes + date_codes
        elif state != "satisfied" or "satisfied" not in role_states or expense_date is None:
            outcome, reasons = "unknown", role_codes + date_codes + ("AUTHORITATIVE_ROLE_REQUIRED",)
        elif any(
            fact.effective_start and expense_date < fact.effective_start
            or fact.effective_end and expense_date > fact.effective_end
            for fact in role_facts
        ):
            outcome, reasons = "unknown", ("STALE_ROLE_FACT",)
        else:
            outcome = "satisfied" if values.intersection(rule.roles) else "not_applicable"
            reasons = () if outcome == "satisfied" else ("ROLE_SCOPE_NOT_MATCHED",)
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids,
            fact_ids=tuple(item.fact_id for item in (*date_facts, *role_facts)),
            reason_codes=reasons,
        )
    if isinstance(rule, GeographicScopeRule):
        state, date_facts, expense_date, date_codes = _applicable_date(facts, comparison)
        geography_state, geography_facts, geography_codes, value = _resolved(
            "employee.geography", facts, comparison
        )
        if state == "conflict" or geography_state == "conflict":
            outcome, reasons = "conflict", date_codes + geography_codes
        elif state != "satisfied" or geography_state != "satisfied" or not value:
            outcome, reasons = "unknown", date_codes + geography_codes + ("AUTHORITATIVE_GEOGRAPHY_REQUIRED",)
        elif any(
            item.effective_start and expense_date < item.effective_start
            or item.effective_end and expense_date > item.effective_end
            for item in geography_facts
        ):
            outcome, reasons = "unknown", ("STALE_GEOGRAPHY_FACT",)
        else:
            outcome = "satisfied" if value in rule.regions else "not_applicable"
            reasons = () if outcome == "satisfied" else ("GEOGRAPHIC_SCOPE_NOT_MATCHED",)
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids,
            fact_ids=tuple(item.fact_id for item in (*date_facts, *geography_facts)),
            reason_codes=reasons,
        )
    if isinstance(rule, RequiredEvidenceRule):
        matching = tuple(
            item for item in context.documents if item.document_type == rule.document_type
        )
        if not context.inventory_complete or any(
            item.extraction_status in {"queued", "processing", "retry_wait", "partial", "failed", "missing"}
            for item in matching
        ):
            outcome, reasons = "unknown", ("REQUIRED_EVIDENCE_INVENTORY_OR_EXTRACTION_INCOMPLETE",)
        elif any(item.conflicting_required_facts for item in matching):
            outcome, reasons = "conflict", ("REQUIRED_EVIDENCE_CONFLICT",)
        else:
            count = sum(
                item.extraction_status == "succeeded" and item.has_usable_evidence
                for item in matching
            )
            outcome = "satisfied" if count >= rule.minimum_count else "violated"
            reasons = () if outcome == "satisfied" else ("REQUIRED_EVIDENCE_MISSING",)
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids, reason_codes=reasons,
            details=(("required_count", str(rule.minimum_count)), ("found_count", str(sum(
                item.extraction_status == "succeeded" and item.has_usable_evidence
                for item in matching
            )))),
        )
    if isinstance(rule, ExceptionRule):
        if rule_id not in context.approved_exception_rule_ids:
            return _result(
                rule_id, rule_code, policy_version_id, kind, "unknown",
                clause_ids=clause_ids, target_rule_ids=tuple(rule.target_rule_ids),
                reason_codes=("EXCEPTION_APPROVAL_UNVERIFIED",),
            )
        checked = evaluate_condition(rule.condition, facts, comparison=comparison)
        outcome = (
            "not_applicable"
            if checked.outcome == "violated"
            else checked.outcome
        )
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids,
            child_results=(checked,),
            fact_ids=checked.fact_ids,
            evidence_ids=checked.evidence_ids,
            reason_codes=checked.reason_codes,
            exception_active=checked.outcome == "satisfied",
            target_rule_ids=tuple(rule.target_rule_ids),
        )
    if isinstance(rule, ApprovalRequirementRule):
        checked = evaluate_condition(rule.condition, facts, comparison=comparison)
        if checked.outcome != "satisfied":
            outcome = "not_applicable" if checked.outcome == "violated" else checked.outcome
            return _result(
                rule_id, rule_code, policy_version_id, kind, outcome,
                clause_ids=clause_ids, child_results=(checked,),
                fact_ids=checked.fact_ids, evidence_ids=checked.evidence_ids,
                reason_codes=checked.reason_codes,
            )
        approval_state, approval_facts, codes, status = _resolved(
            rule.approval_field, facts, comparison
        )
        if approval_state == "conflict":
            outcome, reasons = "conflict", codes
        elif approval_state == "unknown":
            if not approval_facts and context.approval_inventory_complete:
                outcome, reasons = "violated", ("APPROVAL_RECORD_ABSENT",)
            else:
                outcome, reasons = "unknown", codes or ("APPROVAL_RECORD_UNVERIFIED",)
        elif status == rule.required_status:
            outcome, reasons = "satisfied", ()
        elif status == "rejected" and context.approval_inventory_complete:
            outcome, reasons = "violated", ("APPROVAL_REJECTED",)
        else:
            outcome, reasons = "unknown", ("APPROVAL_STATUS_NOT_CONCLUSIVE",)
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids, child_results=(checked,),
            fact_ids=(*checked.fact_ids, *(item.fact_id for item in approval_facts)),
            evidence_ids=(*checked.evidence_ids, *(item.document_id for item in approval_facts if item.document_id)),
            reason_codes=reasons,
        )
    if isinstance(rule, EffectiveDateRestrictionRule):
        if not context.unique_historical_policy_selection:
            return _result(
                rule_id, rule_code, policy_version_id, kind, "unknown",
                clause_ids=clause_ids, reason_codes=("HISTORICAL_POLICY_SELECTION_UNVERIFIED",),
            )
        state, candidates, expense_date, codes = _applicable_date(facts, comparison)
        if state != "satisfied" or expense_date is None:
            return _result(
                rule_id, rule_code, policy_version_id, kind, state,
                clause_ids=clause_ids,
                fact_ids=tuple(item.fact_id for item in candidates),
                reason_codes=codes,
            )
        from_date = date.fromisoformat(rule.from_)
        through = date.fromisoformat(rule.through)
        outcome = "satisfied" if from_date <= expense_date <= through else "not_applicable"
        return _result(
            rule_id, rule_code, policy_version_id, kind, outcome,
            clause_ids=clause_ids,
            fact_ids=tuple(item.fact_id for item in candidates),
            reason_codes=() if outcome == "satisfied" else ("OUTSIDE_EFFECTIVE_DATE_RANGE",),
        )
    return _result(
        rule_id, rule_code, policy_version_id, kind, "unknown",
        clause_ids=clause_ids, reason_codes=("UNSUPPORTED_RULE_KIND",),
    )


def evaluate_rule(
    configuration: object,
    facts: tuple[ReasoningFact, ...] | list[ReasoningFact],
    *,
    rule_id: str,
    rule_code: str,
    policy_version_id: str,
    clause_ids: tuple[str, ...] = (),
    context: EvaluationContext | None = None,
    comparison: FactComparison | None = None,
) -> RuleResult:
    """Validate and evaluate one AST without I/O, clock access, or mutable state."""
    validated = validate_rule_configuration(configuration)
    parsed_facts = tuple(facts)
    context = context or EvaluationContext()
    fact_comparison = comparison or compare_facts(parsed_facts)
    if validated.status is not RuleValidationStatus.VALID or validated.ast is None:
        codes = tuple(issue.code for issue in validated.errors) or ("UNSUPPORTED_RULE_SCHEMA",)
        return _result(
            rule_id, rule_code, policy_version_id, "unsupported",
            "unknown", clause_ids=clause_ids, reason_codes=codes,
        )
    ast: PolicyRuleAst = validated.ast
    warnings = tuple(item.code for item in validated.warnings)
    if ast.applicability is not None:
        applicability = evaluate_condition(
            ast.applicability, parsed_facts, comparison=fact_comparison
        )
        if applicability.outcome != "satisfied":
            if applicability.outcome == "violated":
                outcome: RuleOutcome = "not_applicable"
                reason_codes = ("RULE_NOT_APPLICABLE",)
            else:
                outcome = applicability.outcome
                reason_codes = applicability.reason_codes
            return _result(
                rule_id, rule_code, policy_version_id, ast.rule.kind, outcome,
                clause_ids=clause_ids,
                child_results=(applicability,),
                fact_ids=applicability.fact_ids,
                evidence_ids=applicability.evidence_ids,
                reason_codes=reason_codes,
                warnings=warnings,
            )
    result = _evaluate_body(
        ast.rule,
        rule_id=rule_id,
        rule_code=rule_code,
        policy_version_id=policy_version_id,
        clause_ids=clause_ids,
        facts=parsed_facts,
        context=context,
        comparison=fact_comparison,
    )
    if warnings:
        result = result.model_copy(update={"warnings": tuple(sorted(set(result.warnings + warnings)))})
    return result


def evaluate_rules(
    rules: tuple[Mapping[str, Any], ...] | list[Mapping[str, Any]],
    facts: tuple[ReasoningFact, ...] | list[ReasoningFact],
    *,
    context: EvaluationContext | None = None,
    comparison: FactComparison | None = None,
) -> tuple[RuleResult, ...]:
    """Evaluate every configured rule, then apply only approved active exceptions."""
    parsed_facts = tuple(facts)
    context = context or EvaluationContext()
    fact_comparison = comparison or compare_facts(parsed_facts)
    results = [
        evaluate_rule(
            item["configuration"],
            parsed_facts,
            rule_id=str(item["rule_id"]),
            rule_code=str(item["rule_code"]),
            policy_version_id=str(item["policy_version_id"]),
            clause_ids=tuple(item.get("clause_ids", ())),
            context=context,
            comparison=fact_comparison,
        )
        for item in rules
    ]
    excluded = {
        target
        for result in results
        if result.kind == "exception" and result.exception_active
        for target in result.target_rule_ids
    }
    return tuple(
        result.model_copy(update={
            "outcome": "not_applicable",
            "reason_codes": tuple(sorted(set(result.reason_codes + ("EXCLUDED_BY_APPROVED_EXCEPTION",)))),
            "exception_active": False,
        }) if result.rule_id in excluded else result
        for result in results
    )
