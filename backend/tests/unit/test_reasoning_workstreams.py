from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from backend.app.db.models import Case, ExpenseClaim, ReasoningRun
from backend.app.schemas.reasoning_facts import (
    DocumentInventoryItem,
    EvaluationContext,
    PeriodExpense,
    ReasoningFact,
)
from backend.app.schemas.reasoning_results import (
    CalculationOperand,
    CalculationRequest,
    CalculationResult,
    ConditionResult,
    RuleResult,
)
from backend.app.services.reasoning.calculator import calculate
from backend.app.services.reasoning.claim_snapshot import create_claim_snapshot
from backend.app.services.reasoning.condition_evaluator import (
    evaluate_condition,
    reduce_condition_results,
)
from backend.app.services.reasoning.evidence_snapshot import create_evidence_snapshot
from backend.app.services.reasoning.fact_comparison import compare_facts
from backend.app.services.reasoning.fact_normalizer import normalize_facts
from backend.app.services.reasoning.outcome_reducer import reduce_outcome
from backend.app.services.reasoning.rule_evaluator import evaluate_rule, evaluate_rules
from backend.app.services.reasoning.runner import _receipt_reconciliation_calculations
from backend.app.services.reasoning.snapshot import snapshot_hash
from backend.app.services.reasoning.verifier import independent_verification
from backend.app.services.reasoning.worker import lease_and_process_one

WORKSPACE_ID = UUID("11111111-1111-4111-8111-111111111111")
CASE_ID = UUID("22222222-2222-4222-8222-222222222222")
CLAIM_SNAPSHOT_ID = UUID("33333333-3333-4333-8333-333333333333")


def _fact(field, value, *, source="claim", status="extracted", verified="unverified"):
    source_id = CLAIM_SNAPSHOT_ID if source == "claim" else uuid4()
    return ReasoningFact(
        fact_id=uuid4(),
        field=field,
        data_type="decimal" if field.endswith("amount") else "category",
        raw_value=value,
        normalized_value=value,
        source_type=source,
        source_id=source_id,
        extraction_status=status,
        evidence_verification_status=verified,
    )


def _ast(rule, applicability=None):
    return {
        "schema_version": "policy-rule-ast/1.0",
        "rule": rule,
        "applicability": applicability,
    }


def _record(result, *, rule_id="R1"):
    return RuleResult(
        rule_id=rule_id,
        rule_code=rule_id,
        policy_version_id="PV-1",
        kind="test",
        outcome=result,
    )


def test_claim_and_document_snapshots_are_separate_and_frozen():
    case = {
        "id": CASE_ID,
        "workspace_id": WORKSPACE_ID,
        "version": 4,
        "title": "Dinner",
        "requester_name": "R. Requester",
        "merchant": "Cafe",
        "category": "Meals",
        "amount": Decimal("12.34"),
        "currency": "USD",
        "expense_date": date(2026, 2, 1),
        "description": None,
    }
    claim = create_claim_snapshot(case)
    assert claim.case_version == 4
    with pytest.raises(ValidationError):
        claim.amount = Decimal("99.00")

    doc_id = uuid4()
    evidence = create_evidence_snapshot(
        CASE_ID,
        [{
            "id": doc_id,
            "case_id": CASE_ID,
            "sha256_hash": "a" * 64,
            "processing_status": "succeeded",
            "extraction_data": {
                "schema_version": "phase4-v1",
                "document_type": "receipt",
                "fields": {
                    "total_amount": {
                        "value": "12.34",
                        "normalized_value": "12.34",
                        "status": "extracted",
                        "evidence": [{
                            "document_id": str(doc_id),
                            "page_number": 1,
                            "source_type": "digital_text",
                            "source_quote": "Total 12.34",
                            "character_start": 0,
                            "character_end": 11,
                        }],
                    }
                },
            },
        }],
        inventory_complete=True,
        page_texts={(doc_id, 1): "Total 12.34"},
    )
    facts = normalize_facts(claim, evidence)
    receipt_total = next(item for item in facts if item.field == "receipt.total_amount")
    assert receipt_total.source_type == "document"
    assert receipt_total.document_id == doc_id
    assert receipt_total.source_quote == "Total 12.34"
    assert receipt_total.evidence_verification_status == "unverified"
    assert not any(item.field.startswith(("employee.", "approval.")) for item in facts)
    assert "claim.amount" in {item.field for item in facts}
    with pytest.raises(ValidationError):
        evidence.inventory_complete = False


def test_quote_offset_mismatch_is_preserved_but_not_usable():
    doc_id = uuid4()
    evidence = create_evidence_snapshot(
        CASE_ID,
        [{
            "id": doc_id,
            "processing_status": "succeeded",
            "extraction_data": {
                "document_type": "receipt",
                "fields": {
                    "total_amount": {
                        "value": "12.34",
                        "normalized_value": "12.34",
                        "status": "extracted",
                        "evidence": [{
                            "document_id": str(doc_id),
                            "page_number": 1,
                            "source_type": "digital_text",
                            "source_quote": "wrong quote",
                            "character_start": 0,
                            "character_end": 11,
                        }],
                    }
                },
            },
        }],
        page_texts={(doc_id, 1): "Total 12.34"},
    )
    item = next(item for item in evidence.documents[0].fields if item.name == "total_amount")
    assert item.status == "needs_review"
    assert "EVIDENCE_OFFSET_MISMATCH" in item.validation_codes


@pytest.mark.parametrize(
    ("operator", "value", "expected"),
    [
        ("equals", "50.00", "satisfied"),
        ("not_equals", "40.00", "satisfied"),
        ("greater_than", "40.00", "satisfied"),
        ("greater_than_or_equal", "50.00", "satisfied"),
        ("less_than", "60.00", "satisfied"),
        ("less_than_or_equal", "50.00", "satisfied"),
        ("in", ["40.00", "50.00"], "satisfied"),
        ("not_in", ["40.00", "60.00"], "satisfied"),
    ],
)
def test_comparison_operators_evaluate(operator, value, expected):
    condition = {
        "kind": "comparison",
        "field": "claim.amount",
        "operator": operator,
        "value": value,
    }
    facts = (_fact("claim.amount", "50.00"),)
    assert evaluate_condition(condition, facts).outcome == expected


@pytest.mark.parametrize(
    ("kind", "first", "second", "expected"),
    [
        ("all", "conflict", "satisfied", "conflict"),
        ("all", "violated", "unknown", "violated"),
        ("all", "unknown", "satisfied", "unknown"),
        ("all", "not_applicable", "satisfied", "satisfied"),
        ("all", "not_applicable", "not_applicable", "not_applicable"),
        ("any", "conflict", "satisfied", "conflict"),
        ("any", "satisfied", "unknown", "satisfied"),
        ("any", "unknown", "violated", "unknown"),
        ("any", "not_applicable", "violated", "violated"),
        ("any", "not_applicable", "not_applicable", "not_applicable"),
    ],
)
def test_condition_truth_table_precedence(kind, first, second, expected):
    children = (ConditionResult(outcome=first, condition_kind="leaf"),
                ConditionResult(outcome=second, condition_kind="leaf"))
    assert reduce_condition_results(kind, children) == expected


def test_existence_distinguishes_absence_from_invalid_candidates():
    missing = {"kind": "existence", "field": "claim.category", "operator": "missing"}
    exists = {"kind": "existence", "field": "claim.category", "operator": "exists"}
    assert evaluate_condition(missing, ()).outcome == "satisfied"
    assert evaluate_condition(exists, ()).outcome == "violated"
    assert evaluate_condition(
        missing, (_fact("claim.category", None, status="invalid"),)
    ).outcome == "unknown"


def test_cross_source_amount_mismatch_is_not_flattened():
    claim_amount = _fact("claim.amount", "50.00")
    receipt_amount = _fact("receipt.total_amount", "60.00", source="document")
    conflicts = compare_facts((claim_amount, receipt_amount))
    assert any(item.cross_source and item.reason_code == "CLAIM_DOCUMENT_AMOUNT_MISMATCH"
               for item in conflicts.conflicts)
    condition = {
        "kind": "comparison",
        "field": "claim.amount",
        "operator": "less_than_or_equal",
        "value": "100.00",
    }
    assert evaluate_condition(condition, (claim_amount, receipt_amount),
                              comparison=conflicts).outcome == "conflict"


def test_every_rule_kind_is_safe_for_missing_or_supported_inputs():
    facts = (
        _fact("claim.category", "Travel"),
        _fact("claim.amount", "50.00"),
        _fact("claim.currency", "USD"),
        _fact("claim.expense_date", "2026-05-14"),
    )
    condition = {
        "kind": "comparison",
        "field": "claim.category",
        "operator": "equals",
        "value": "Travel",
    }
    rules = [
        {"kind": "eligibility", "condition": condition},
        {"kind": "category_restriction", "allowed_categories": ["Travel"]},
        {"kind": "transaction_cap", "amount_field": "claim.amount", "limit": "100.00",
         "currency": "USD", "operator": "less_than_or_equal"},
        {"kind": "period_cap", "period": "monthly", "amount_field": "claim.amount",
         "limit": "500.00", "currency": "USD", "employee_field": "employee.employee_id"},
        {"kind": "currency_restriction", "allowed": ["USD"]},
        {"kind": "role_scope", "roles": ["L4"], "as_of_field": "claim.expense_date"},
        {"kind": "geographic_scope", "regions": ["NA"], "as_of_field": "claim.expense_date"},
        {"kind": "required_evidence", "document_type": "receipt", "minimum_count": 1},
        {"kind": "exception", "condition": condition, "target_rule_ids": ["R1"],
         "effect": "exclude_rule"},
        {"kind": "approval_requirement", "condition": condition,
         "approval_field": "approval.record_status", "required_status": "approved"},
        {"kind": "effective_date_restriction", "from": "2026-01-01", "through": "2026-12-31"},
    ]
    results = [
        evaluate_rule(_ast(rule), facts, rule_id=f"R{index}", rule_code=f"R{index}",
                      policy_version_id="PV-1")
        for index, rule in enumerate(rules)
    ]
    assert [item.kind for item in results] == [rule["kind"] for rule in rules]
    assert results[0].outcome == results[1].outcome == results[2].outcome == "satisfied"
    assert results[3].outcome == "unknown"
    assert results[4].outcome == "satisfied"
    assert results[5].outcome == results[6].outcome == "unknown"
    assert results[7].outcome == "unknown"
    assert results[8].outcome == "unknown"
    assert results[9].outcome == "unknown"
    assert results[10].outcome == "unknown"


def test_approved_exception_only_excludes_named_rule():
    facts = (_fact("claim.category", "Travel"),)
    condition = {
        "kind": "comparison",
        "field": "claim.category",
        "operator": "equals",
        "value": "Travel",
    }
    exception = {
        "rule_id": "EX-1",
        "rule_code": "EX-1",
        "policy_version_id": "PV-1",
        "configuration": _ast({
            "kind": "exception",
            "condition": condition,
            "target_rule_ids": ["CAP-1"],
            "effect": "exclude_rule",
        }),
    }
    target = {
        "rule_id": "CAP-1",
        "rule_code": "CAP-1",
        "policy_version_id": "PV-1",
        "configuration": _ast({
            "kind": "eligibility",
            "condition": condition,
        }),
    }
    results = evaluate_rules(
        [exception, target],
        facts,
        context=EvaluationContext(approved_exception_rule_ids=("EX-1",)),
    )
    assert results[0].exception_active
    assert results[1].outcome == "not_applicable"
    assert "EXCLUDED_BY_APPROVED_EXCEPTION" in results[1].reason_codes


def test_period_cap_requires_authoritative_employee_and_complete_period_data():
    facts = (
        _fact("claim.amount", "50.00"),
        _fact("claim.currency", "USD"),
        _fact("claim.expense_date", "2026-05-14"),
    )
    config = _ast({
        "kind": "period_cap",
        "period": "monthly",
        "amount_field": "claim.amount",
        "limit": "500.00",
        "currency": "USD",
        "employee_field": "employee.employee_id",
    })
    result = evaluate_rule(config, facts, rule_id="PC-1", rule_code="PC-1",
                           policy_version_id="PV-1")
    assert result.outcome == "unknown"
    assert "PERIOD_DATA_INCOMPLETE_OR_EMPLOYEE_UNKNOWN" in result.reason_codes

    employee = ReasoningFact(
        fact_id=uuid4(),
        field="employee.employee_id",
        data_type="text",
        raw_value="tenant-user-1",
        normalized_value="tenant-user-1",
        source_type="authoritative",
        source_id=uuid4(),
        extraction_status="extracted",
        evidence_verification_status="verified",
    )
    amount_fact = next(item for item in facts if item.field == "claim.amount")
    expenses = (
        PeriodExpense(
            fact_id=amount_fact.fact_id,
            employee_id="tenant-user-1",
            amount=Decimal("50.00"),
            currency="USD",
            expense_date=date(2026, 5, 14),
            source_type="authoritative",
            evidence_verification_status="verified",
        ),
        PeriodExpense(
            fact_id=uuid4(),
            employee_id="tenant-user-1",
            amount=Decimal("100.00"),
            currency="USD",
            expense_date=date(2026, 5, 7),
            source_type="authoritative",
            evidence_verification_status="verified",
        ),
    )
    result = evaluate_rule(
        config, (*facts, employee), rule_id="PC-1", rule_code="PC-1",
        policy_version_id="PV-1",
        context=EvaluationContext(period_expenses=expenses, period_data_complete=True),
    )
    assert result.outcome == "satisfied"


def test_approval_and_effective_date_safety_require_authoritative_state():
    facts = (
        _fact("claim.category", "Travel"),
        _fact("claim.expense_date", "2026-05-14"),
    )
    condition = {
        "kind": "comparison",
        "field": "claim.category",
        "operator": "equals",
        "value": "Travel",
    }
    approval = _ast({
        "kind": "approval_requirement",
        "condition": condition,
        "approval_field": "approval.record_status",
        "required_status": "approved",
    })
    assert evaluate_rule(approval, facts, rule_id="A", rule_code="A",
                         policy_version_id="PV").outcome == "unknown"
    approval_fact = ReasoningFact(
        fact_id=uuid4(),
        field="approval.record_status",
        data_type="category",
        raw_value="approved",
        normalized_value="approved",
        source_type="authoritative",
        source_id=uuid4(),
        extraction_status="extracted",
        evidence_verification_status="verified",
    )
    assert evaluate_rule(approval, (*facts, approval_fact), rule_id="A",
                         rule_code="A", policy_version_id="PV").outcome == "satisfied"

    effective = _ast({
        "kind": "effective_date_restriction",
        "from": "2026-05-14",
        "through": "2026-05-14",
    })
    assert evaluate_rule(effective, facts, rule_id="D", rule_code="D",
                         policy_version_id="PV").outcome == "unknown"
    assert evaluate_rule(
        effective, facts, rule_id="D", rule_code="D", policy_version_id="PV",
        context=EvaluationContext(unique_historical_policy_selection=True),
    ).outcome == "satisfied"


def test_required_evidence_uses_complete_inventory_and_processing_state():
    config = _ast({
        "kind": "required_evidence",
        "document_type": "receipt",
        "minimum_count": 1,
    })
    pending = evaluate_rule(
        config, (), rule_id="E", rule_code="E", policy_version_id="PV",
        context=EvaluationContext(
            inventory_complete=True,
            documents=(DocumentInventoryItem(
                document_id=uuid4(), document_type="receipt", extraction_status="processing"
            ),),
        ),
    )
    absent = evaluate_rule(
        config, (), rule_id="E", rule_code="E", policy_version_id="PV",
        context=EvaluationContext(inventory_complete=True),
    )
    present = evaluate_rule(
        config, (), rule_id="E", rule_code="E", policy_version_id="PV",
        context=EvaluationContext(
            inventory_complete=True,
            documents=(DocumentInventoryItem(
                document_id=uuid4(), document_type="receipt",
                extraction_status="succeeded", has_usable_evidence=True,
            ),),
        ),
    )
    assert pending.outcome == "unknown"
    assert absent.outcome == "violated"
    assert present.outcome == "satisfied"


def test_decimal_calculator_currency_scale_rounding_and_reconciliation():
    jpy = calculate(CalculationRequest(
        calculation_id="J1",
        operation="sum",
        operands=(
            CalculationOperand(operand_id="a", amount=Decimal(100), currency="JPY"),
            CalculationOperand(operand_id="b", amount=Decimal(20), currency="JPY"),
        ),
        result_currency="JPY",
        rule_version="formula/1",
    ))
    assert jpy.status == "calculated"
    assert jpy.scale == 0
    assert jpy.quantized_result == "120"

    excess = calculate(CalculationRequest(
        calculation_id="USD1",
        operation="sum",
        operands=(CalculationOperand(operand_id="a", amount=Decimal("1.005"), currency="USD"),),
        result_currency="USD",
        rule_version="formula/1",
    ))
    assert excess.status == "unknown"
    assert excess.reason_codes == ("UNSUPPORTED_PRECISION",)

    rounded = calculate(CalculationRequest(
        calculation_id="USD2",
        operation="sum",
        operands=(CalculationOperand(operand_id="a", amount=Decimal("1.005"), currency="USD"),),
        result_currency="USD",
        rounding_authorized=True,
        rule_version="formula/1",
    ))
    assert rounded.status == "calculated"
    assert rounded.quantized_result == "1.01"

    mismatch = calculate(CalculationRequest(
        calculation_id="REC1",
        operation="reconcile",
        operands=(
            CalculationOperand(operand_id="subtotal", amount=Decimal("10.00"), currency="USD"),
            CalculationOperand(operand_id="tax", amount=Decimal("2.00"), currency="USD"),
            CalculationOperand(operand_id="total", amount=Decimal("13.00"), currency="USD"),
        ),
        result_currency="USD",
        rule_version="formula/1",
    ))
    assert mismatch.status == "mismatch"
    assert mismatch.reason_codes == ("RECONCILIATION_MISMATCH",)


def test_outcome_reducer_never_hides_uncertainty_or_verification_failure():
    result = reduce_outcome(
        (_record("violated", rule_id="CAP"), _record("unknown", rule_id="DATE")),
        verification_passed=True,
    )
    assert result.outcome == "needs_review"
    assert "FACT_MISSING" not in result.reason_codes

    definitive = reduce_outcome(
        (_record("violated", rule_id="CAP"), _record("satisfied", rule_id="DATE")),
        verification_passed=True,
    )
    assert definitive.outcome == "ineligible"

    no_verifier = reduce_outcome((_record("satisfied"),), verification_passed=None)
    assert no_verifier.outcome == "needs_review"


def test_verifier_detects_missing_clause_duplicate_result_and_hash_mismatch():
    rule = _record("satisfied", rule_id="R1")
    snapshot = {
        "snapshot_schema_version": "ruletrace-reasoning-snapshot/1.0",
        "policy_candidates": [{
            "policy_id": "P1",
            "version_id": "V1",
            "effective_from": "2026-01-01",
            "effective_until": None,
            "history_hash": "a" * 64,
            "source_event_ids": ["e" * 36],
        }],
        "evidence": {
            "inventory_complete": True,
            "documents": [],
        },
        "facts": [],
        "rule_ids": ("R1",),
        "rule_results": [{
            "rule_id": "R1",
            "outcome": "satisfied",
            "clause_ids": [],
        }],
    }
    state, checks = independent_verification(
        snapshot=snapshot,
        rule_results=(rule,),
        calculations=(),
        snapshot_hash="f" * 64,
        relational_facts=(),
        relational_rule_results=({"rule_id": "R1", "outcome": "satisfied"},),
    )
    codes = {check["code"] for check in checks}
    assert state == "failed"
    assert "CANONICAL_SNAPSHOT_HASH" in codes
    assert "RULE_CLAUSE_COVERAGE" in codes


def test_verifier_rejects_lifecycle_interval_outside_claim_date():
    snapshot = {
        "claim": {"expense_date": "2026-06-15"},
        "policy_candidates": [{
            "policy_id": "P1",
            "version_id": "V1",
            "scope_key": "global",
            "effective_from": "2026-06-16",
            "effective_until": None,
            "history_hash": "a" * 64,
            "source_event_ids": ["event-1"],
        }],
        "evidence": {"inventory_complete": True, "documents": []},
        "facts": [],
        "rule_ids": [],
        "rule_results": [],
        "policy_rules": [],
        "policy_clauses": [],
        "calculations": [],
    }

    state, checks = independent_verification(
        snapshot=snapshot,
        rule_results=(),
        calculations=(),
        snapshot_hash=None,
    )

    assert state == "failed"
    assert next(
        check["status"]
        for check in checks
        if check["code"] == "FROZEN_LIFECYCLE_PROVENANCE"
    ) == "failed"


def test_receipt_reconciliation_preserves_fact_sources_and_verifies_decimal_total():
    document_id = uuid4()
    values = (
        ("receipt.subtotal", "60.00"),
        ("receipt.tax_amount", "4.80"),
        ("receipt.tip_amount", "0.00"),
        ("receipt.total_amount", "64.80"),
        ("receipt.currency", "USD"),
    )
    facts = tuple(
        ReasoningFact(
            fact_id=uuid4(),
            field=field,
            data_type="decimal" if field != "receipt.currency" else "category",
            raw_value=value,
            normalized_value=value,
            source_type="document",
            source_id=document_id,
            document_id=document_id,
            page_number=1,
            source_quote=f"{field}: {value}",
            extraction_status="extracted",
            evidence_verification_status="unverified",
        )
        for field, value in values
    )
    calculations = _receipt_reconciliation_calculations(facts)
    calculation = calculations[0]
    snapshot = {
        "claim": {"expense_date": "2026-06-15"},
        "policy_candidates": [{
            "policy_id": "P1",
            "version_id": "V1",
            "scope_key": "global",
            "effective_from": "2026-01-01",
            "effective_until": None,
            "history_hash": "a" * 64,
            "source_event_ids": ["event-1"],
        }],
        "evidence": {"inventory_complete": True, "documents": []},
        "facts": [],
        "rule_ids": [],
        "rule_results": [],
        "policy_rules": [],
        "policy_clauses": [],
        "calculations": [item.model_dump(mode="json") for item in calculations],
    }

    state, checks = independent_verification(
        snapshot=snapshot,
        rule_results=(),
        calculations=calculations,
        snapshot_hash=snapshot_hash(snapshot),
    )

    assert len(calculations) == 1
    assert calculation.status == "calculated"
    assert calculation.quantized_result == "64.80"
    assert all(fact.evidence_verification_status == "unverified" for fact in facts)
    assert state == "passed"
    assert next(
        check["status"]
        for check in checks
        if check["code"] == "CRITICAL_CALCULATION_RECOMPUTATION"
    ) == "passed"


def test_verifier_detects_altered_evaluator_calculation():
    calculation = CalculationResult(
        calculation_id="C1",
        operation="subtract",
        status="calculated",
        currency="USD",
        currency_registry_version="currency-scale-registry/1.0",
        scale=2,
        quantum="0.01",
        rounding_mode="ROUND_HALF_UP",
        operand_values=(("claim", "100.00"), ("limit", "25.00")),
        quantized_result="75.00",
        rule_version="rule/1",
    )
    altered = calculation.model_copy(update={"quantized_result": "74.99"})
    snapshot = {
        "policy_candidates": [{
            "policy_id": "P1",
            "version_id": "V1",
            "effective_from": "2026-01-01",
            "effective_until": None,
            "history_hash": "a" * 64,
            "source_event_ids": ["e1"],
        }],
        "evidence": {"inventory_complete": True, "documents": []},
        "facts": [],
        "rule_ids": ("R1",),
        "rule_results": [{
            "rule_id": "R1",
            "outcome": "satisfied",
            "clause_ids": ["C1"],
        }],
    }
    state, checks = independent_verification(
        snapshot=snapshot,
        rule_results=(_record("satisfied", rule_id="R1"),),
        calculations=(altered,),
        snapshot_hash=None,
    )
    assert state == "failed"
    assert any(
        check["code"] == "CRITICAL_CALCULATION_RECOMPUTATION"
        and check["status"] == "failed"
        for check in checks
    )


def test_reasoning_worker_claim_is_terminal_and_duplicate_processing_is_safe(database):
    _engine, factory = database
    case_id = uuid4()
    with factory() as session:
        case = Case(
            id=case_id,
            workspace_id=WORKSPACE_ID,
            case_number="RT-WORKER-TEST",
            title="Worker test",
            status="submitted",
            created_by="local-development-admin",
            updated_by="local-development-admin",
            version=2,
        )
        session.add(case)
        session.flush()
        session.add(ExpenseClaim(
            workspace_id=WORKSPACE_ID,
            case_id=case_id,
            requester_name="Worker",
            merchant="Test",
            category="Travel",
            amount=Decimal("10.00"),
            currency="USD",
            expense_date=date(2026, 6, 1),
        ))
        run = ReasoningRun(
            workspace_id=WORKSPACE_ID,
            case_id=case_id,
            case_version=2,
            status="queued",
            idempotency_key="worker-test-key",
        )
        session.add(run)
        session.commit()
        run_id = run.id

    with factory() as session:
        leased = lease_and_process_one(session, worker_id="worker-test")
        assert leased is not None
        assert leased.id == run_id
        assert leased.status == "completed", leased.error_message
        assert leased.outcome == "needs_review"

        terminal = lease_and_process_one(session, worker_id="worker-test")
        assert terminal is None
