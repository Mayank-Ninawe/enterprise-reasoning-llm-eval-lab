from __future__ import annotations

import hashlib
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from backend.app.schemas.policy_rule_ast import (
    RuleValidationStatus,
    validate_rule_configuration,
)
from backend.app.schemas.reasoning_results import CalculationResult, RuleResult
from backend.app.services.reasoning.snapshot import (
    snapshot_hash as canonical_snapshot_hash,
)


def independent_verification(
    *,
    snapshot: dict,
    rule_results: tuple[RuleResult, ...],
    calculations: tuple[CalculationResult, ...],
    snapshot_hash: str | None = None,
    relational_facts: tuple[dict, ...] = (),
    relational_rule_results: tuple[dict, ...] = (),
) -> tuple[str, list[dict]]:
    checks: list[dict] = []
    passed = True

    # Independent snapshot hash presence check.
    checks.append({
        "code": "SNAPSHOT_PROJECTION_PRESENT",
        "status": "passed" if snapshot else "failed",
    })
    if not snapshot:
        passed = False
    hash_status = "passed"
    if snapshot_hash is not None:
        hash_status = "passed" if canonical_snapshot_hash(snapshot) == snapshot_hash else "failed"
    else:
        hash_status = "unknown"
    checks.append({
        "code": "CANONICAL_SNAPSHOT_HASH",
        "status": hash_status,
    })
    if hash_status != "passed":
        passed = False

    candidates = snapshot.get("policy_candidates", ())
    lifecycle_valid = bool(candidates) and not snapshot.get("lifecycle_selection_errors")
    seen_intervals: set[tuple[str, str, str, str, str | None]] = set()
    expense_date = None
    claim = snapshot.get("claim", {})
    if isinstance(claim, dict):
        try:
            expense_date = date.fromisoformat(claim.get("expense_date", ""))
        except (TypeError, ValueError):
            lifecycle_valid = False
    else:
        lifecycle_valid = False
    for candidate in candidates:
        try:
            effective_from = date.fromisoformat(candidate.get("effective_from", ""))
            effective_until_value = candidate.get("effective_until")
            effective_until = (
                date.fromisoformat(effective_until_value)
                if effective_until_value is not None
                else None
            )
        except (TypeError, ValueError):
            lifecycle_valid = False
            effective_from = None
            effective_until = None
        interval_key = (
            str(candidate.get("policy_id", "")),
            str(candidate.get("version_id", "")),
            str(candidate.get("scope_key", "")),
            str(candidate.get("effective_from", "")),
            candidate.get("effective_until"),
        )
        history_hash = candidate.get("history_hash")
        event_ids = candidate.get("source_event_ids", ())
        if (
            not isinstance(history_hash, str)
            or re.fullmatch(r"[0-9a-f]{64}", history_hash) is None
            or not isinstance(event_ids, (list, tuple))
            or not event_ids
            or len({str(item) for item in event_ids}) != len(event_ids)
        ):
            lifecycle_valid = False
        if (
            effective_from is None
            or (effective_until is not None and effective_until < effective_from)
            or expense_date is None
            or effective_from > expense_date
            or (effective_until is not None and effective_until < expense_date)
        ):
            lifecycle_valid = False
        if interval_key in seen_intervals:
            lifecycle_valid = False
        seen_intervals.add(interval_key)
    checks.append({
        "code": "FROZEN_LIFECYCLE_PROVENANCE",
        "status": "passed" if lifecycle_valid else "failed",
    })
    if not lifecycle_valid:
        passed = False

    evidence_valid = True
    evidence = snapshot.get("evidence", {})
    if isinstance(evidence, dict) and evidence.get("inventory_complete") is not True:
        evidence_valid = False
    for document in evidence.get("documents", ()) if isinstance(evidence, dict) else ():
        if not document.get("document_id") or not document.get("sha256_hash"):
            evidence_valid = False
        if not document.get("processing_job_id") or not document.get("extraction_id"):
            evidence_valid = False
        if not document.get("processing_job_checksum") or not document.get("pipeline_version") or not document.get("extraction_schema_version"):
            evidence_valid = False
        if document.get("extraction_status") not in {"succeeded", "partial"}:
            evidence_valid = False
        for field in document.get("fields", ()):
            for reference in field.get("evidence", ()):
                if reference.get("source_type") == "spreadsheet":
                    location_valid = bool(reference.get("sheet_name") and reference.get("cell_reference"))
                else:
                    location_valid = bool(reference.get("page_number"))
                if not location_valid:
                    evidence_valid = False
                if not reference.get("source_quote"):
                    evidence_valid = False
    checks.append({
        "code": "DOCUMENT_EXTRACTION_PROVENANCE",
        "status": "passed" if evidence_valid else "failed",
    })
    if not evidence_valid:
        passed = False

    snapshot_fact_entries = snapshot.get("facts", ())
    snapshot_result_entries = snapshot.get("rule_results", ())
    fact_projection_match = (
        len(relational_facts) == len(snapshot_fact_entries)
        and all(
            projection.get("fact_id") == str(source.get("fact_id"))
            and projection.get("field") == source.get("field")
            and projection.get("normalized_value") == source.get("normalized_value")
            for source in snapshot_fact_entries
            for projection in relational_facts
            if projection.get("fact_id") == str(source.get("fact_id"))
        )
    ) if snapshot_fact_entries else not relational_facts
    result_projection_match = (
        len(relational_rule_results) == len(snapshot_result_entries)
        and all(
            projection.get("rule_id") == str(source.get("rule_id"))
            and projection.get("outcome") == source.get("outcome")
            for source in snapshot_result_entries
            for projection in relational_rule_results
            if projection.get("rule_id") == str(source.get("rule_id"))
        )
    ) if snapshot_result_entries else not relational_rule_results
    checks.append({
        "code": "RELATIONAL_PROJECTION_MATCH",
        "status": "passed" if fact_projection_match and result_projection_match else "failed",
    })
    if not (fact_projection_match and result_projection_match):
        passed = False

    clause_coverage = all(
        bool(entry.get("clause_ids"))
        for entry in snapshot_result_entries
        if entry.get("outcome") in {"satisfied", "violated", "unknown", "conflict"}
    )
    checks.append({
        "code": "RULE_CLAUSE_COVERAGE",
        "status": "passed" if clause_coverage else "failed",
    })
    if not clause_coverage:
        passed = False

    policy_rules = snapshot.get("policy_rules", ())
    policy_clauses = snapshot.get("policy_clauses", ())
    rules_by_id = {
        str(entry.get("rule_id")): entry
        for entry in policy_rules
        if isinstance(entry, dict) and entry.get("rule_id")
    }
    clauses_by_id = {
        str(entry.get("clause_id")): entry
        for entry in policy_clauses
        if isinstance(entry, dict) and entry.get("clause_id")
    }
    provenance_valid = len(rules_by_id) == len(policy_rules)
    referenced_clause_ids: set[str] = set()
    for result in rule_results:
        provenance = rules_by_id.get(result.rule_id)
        if (
            provenance is None
            or provenance.get("policy_version_id") != result.policy_version_id
            or provenance.get("rule_format") != "canonical_ast"
            or validate_rule_configuration(provenance.get("rule_configuration")).status
            is not RuleValidationStatus.VALID
        ):
            provenance_valid = False
            continue
        links = provenance.get("clause_links", ())
        linked_ids = {
            str(link.get("clause_id"))
            for link in links
            if isinstance(link, dict) and link.get("clause_id")
        }
        result_clause_ids = set(result.clause_ids)
        if linked_ids != result_clause_ids or len(linked_ids) != len(links):
            provenance_valid = False
        referenced_clause_ids.update(linked_ids)

    for clause_id in referenced_clause_ids:
        clause = clauses_by_id.get(clause_id)
        if clause is None:
            provenance_valid = False
            continue
        excerpt = clause.get("excerpt")
        document_checksum = clause.get("source_document_sha256_hash")
        job_id = clause.get("processing_job_id")
        extraction_id = clause.get("extraction_id")
        expected_source_hash = (
            hashlib.sha256(
                f"{document_checksum}:{job_id}:{extraction_id}".encode()
            ).hexdigest()
            if document_checksum and job_id and extraction_id
            else None
        )
        if (
            not isinstance(excerpt, str)
            or hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
            != clause.get("excerpt_hash")
            or not document_checksum
            or document_checksum != clause.get("document_checksum")
            or expected_source_hash != clause.get("source_snapshot_hash")
        ):
            provenance_valid = False
    if referenced_clause_ids != set(clauses_by_id):
        provenance_valid = False
    checks.append({
        "code": "RULE_AND_CLAUSE_PROVENANCE",
        "status": "passed" if provenance_valid else "failed",
    })
    if not provenance_valid:
        passed = False

    calculation_entries = snapshot.get("calculations", ())
    calculations_match = (
        len(calculation_entries) == len(calculations)
        and {
            entry.get("calculation_id"): entry
            for entry in calculation_entries
            if isinstance(entry, dict)
        }
        == {
            result.calculation_id: result.model_dump(mode="json")
            for result in calculations
        }
    )
    checks.append({
        "code": "CALCULATION_SNAPSHOT_MATCH",
        "status": "passed" if calculations_match else "failed",
    })
    if not calculations_match:
        passed = False

    # Independent critical calculation re-derivation.
    for calculation in calculations:
        try:
            values = tuple(
                Decimal(value)
                for _, value in calculation.operand_values
                if value is not None
            )
            if calculation.operation in {"sum", "reconcile"}:
                operands = values if calculation.operation == "sum" else values[:-1]
                unrounded = sum(operands, Decimal(0))
            elif calculation.operation == "subtract":
                unrounded = values[0] - values[1]
            elif calculation.operation == "minimum":
                unrounded = min(values)
            elif calculation.operation == "maximum":
                unrounded = max(values)
            else:
                unrounded = None
            quantum = Decimal(calculation.quantum or "1")
            independently_quantized = (
                unrounded.quantize(quantum, rounding=ROUND_HALF_UP)
                if unrounded is not None
                else None
            )
            independently_formatted = (
                format(independently_quantized, "f")
                if independently_quantized is not None
                else None
            )
            status = (
                "passed"
                if independently_formatted == calculation.quantized_result
                else "failed"
            )
        except (ArithmeticError, InvalidOperation, IndexError):
            status = "failed"
        checks.append({
            "code": "CRITICAL_CALCULATION_RECOMPUTATION",
            "status": status,
            "calculation_id": calculation.calculation_id,
        })
        if status != "passed":
            passed = False

    # Rule coverage and no skipped rule.
    declared_rules = snapshot.get("rule_ids", ())
    recorded_rule_ids = tuple(result.rule_id for result in rule_results)
    coverage = tuple(sorted(declared_rules)) == tuple(sorted(recorded_rule_ids))
    checks.append({
        "code": "RULE_RESULT_COVERAGE",
        "status": "passed" if coverage else "failed",
    })
    if not coverage:
        passed = False

    # Conflicts, unknowns and unsupported inputs must remain visible.
    unsafe_results = tuple(
        result for result in rule_results
        if result.outcome in {"unknown", "conflict"}
    )
    checks.append({
        "code": "UNRESOLVED_RESULT_ABSTENTION",
        "status": "passed" if not unsafe_results else "unknown",
    })
    if unsafe_results:
        passed = False

    return ("passed" if passed else "failed"), checks
