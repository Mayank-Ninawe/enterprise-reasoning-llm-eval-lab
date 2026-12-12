from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import AppError
from backend.app.db.models import (
    Document,
    DocumentExtraction,
    DocumentPage,
    DocumentProcessingJob,
    ExpenseClaim,
    Policy,
    PolicyClause,
    PolicyEffectiveInterval,
    PolicyRule,
    PolicyRuleClause,
    ReasoningRuleResult,
    ReasoningRun,
    ReasoningVerification,
)
from backend.app.db.models.reasoning import ReasoningFact as ReasoningFactRow
from backend.app.schemas.reasoning_facts import EvaluationContext, ReasoningFact
from backend.app.schemas.reasoning_results import (
    CalculationOperand,
    CalculationRequest,
    CalculationResult,
)
from backend.app.services.policy_lifecycle_service import (
    verify_policy_projection_for_workspace,
)
from backend.app.services.reasoning.calculator import calculate
from backend.app.services.reasoning.claim_snapshot import create_claim_snapshot
from backend.app.services.reasoning.evidence_snapshot import create_evidence_snapshot
from backend.app.services.reasoning.fact_comparison import compare_facts
from backend.app.services.reasoning.fact_normalizer import normalize_facts
from backend.app.services.reasoning.outcome_reducer import reduce_outcome
from backend.app.services.reasoning.rule_evaluator import evaluate_rules
from backend.app.services.reasoning.snapshot import snapshot_hash
from backend.app.services.reasoning.verifier import independent_verification


def _receipt_reconciliation_calculations(
    facts: tuple[ReasoningFact, ...],
) -> tuple[CalculationResult, ...]:
    fields = ("receipt.subtotal", "receipt.tax_amount", "receipt.tip_amount", "receipt.total_amount")
    by_document: dict[UUID, dict[str, list[ReasoningFact]]] = {}
    for fact in facts:
        if fact.source_type == "document" and fact.document_id is not None:
            by_document.setdefault(fact.document_id, {}).setdefault(fact.field, []).append(fact)

    calculations = []
    for document_id, document_facts in sorted(by_document.items(), key=lambda item: str(item[0])):
        currency_facts = document_facts.get("receipt.currency", ())
        required = [document_facts.get(field, ()) for field in fields]
        if len(currency_facts) != 1 or any(len(items) != 1 for items in required):
            continue
        selected = [items[0] for items in required]
        selected.append(currency_facts[0])
        if any(
            item.extraction_status != "extracted"
            or not isinstance(item.normalized_value, str)
            or not item.source_quote
            or item.page_number is None
            for item in selected
        ):
            continue
        currency = currency_facts[0].normalized_value
        if not isinstance(currency, str):
            continue
        try:
            operands = tuple(
                CalculationOperand(
                    operand_id=field.removeprefix("receipt."),
                    amount=Decimal(fact.normalized_value),
                    currency=currency,
                    fact_id=fact.fact_id,
                )
                for field, fact in zip(fields, selected[:len(fields)], strict=True)
            )
        except (InvalidOperation, TypeError, ValueError):
            continue
        calculations.append(calculate(CalculationRequest(
            calculation_id=f"receipt-total-reconciliation:{document_id}",
            operation="reconcile",
            operands=operands,
            result_currency=currency,
            rounding_authorized=False,
            rule_version="receipt-total-reconciliation/1.0",
        )))
    return tuple(calculations)


def create_reasoning_run(
    session: Session,
    *,
    workspace_id: UUID,
    case_id: UUID,
    case_version: int,
    idempotency_key: str,
) -> ReasoningRun:
    existing = session.scalar(
        select(ReasoningRun).where(
            ReasoningRun.workspace_id == workspace_id,
            ReasoningRun.case_id == case_id,
            ReasoningRun.idempotency_key == idempotency_key,
        )
    )
    if existing:
        if existing.case_version != case_version:
            raise AppError(
                409,
                "IDEMPOTENCY_REQUEST_CONFLICT",
                "The idempotency key was reused for a different case version.",
            )
        return existing

    run = ReasoningRun(
        workspace_id=workspace_id,
        case_id=case_id,
        case_version=case_version,
        idempotency_key=idempotency_key,
        status="queued",
        snapshot_schema_version="ruletrace-reasoning-snapshot/1.0",
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def process_reasoning_run(
    session: Session,
    *,
    workspace_id: UUID,
    run_id: UUID,
    worker_id: str | None = None,
    lease_expires_at: datetime | None = None,
) -> ReasoningRun:
    run = session.scalar(
        select(ReasoningRun).where(
            ReasoningRun.workspace_id == workspace_id,
            ReasoningRun.id == run_id,
        ).with_for_update()
    )
    if run is None:
        raise AppError(404, "NOT_FOUND", "The requested reasoning run was not found.")
    if run.status in {"completed", "failed"}:
        return run
    if worker_id is not None:
        now = datetime.now(UTC)
        if (
            run.status != "running"
            or run.worker_id != worker_id
            or run.lease_expires_at is None
            or lease_expires_at is None
            or run.lease_expires_at != lease_expires_at
            or run.lease_expires_at <= now
        ):
            return run
    if run.status != "running":
        run.status = "running"
        run.started_at = run.started_at or datetime.now(UTC)
        run.attempt_count += 1
        session.commit()

    claim_row = session.scalar(
        select(ExpenseClaim).where(
            ExpenseClaim.workspace_id == workspace_id,
            ExpenseClaim.case_id == run.case_id,
        )
    )
    if claim_row is None:
        run.status = "failed"
        run.error_code = "CLAIM_SNAPSHOT_UNAVAILABLE"
        session.commit()
        return run

    claim = create_claim_snapshot({
        "id": run.case_id,
        "workspace_id": workspace_id,
        "version": run.case_version,
        "title": "",
        "requester_name": claim_row.requester_name,
        "merchant": claim_row.merchant,
        "category": claim_row.category,
        "amount": claim_row.amount,
        "currency": claim_row.currency,
        "expense_date": claim_row.expense_date,
        "description": claim_row.description,
    })

    documents = list(session.scalars(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.case_id == run.case_id,
        )
    ))
    doc_inputs = []
    page_texts: dict[tuple[UUID, int], str] = {}
    for document in documents:
        job = session.scalar(
            select(DocumentProcessingJob).where(
                DocumentProcessingJob.workspace_id == workspace_id,
                DocumentProcessingJob.document_id == document.id,
            ).order_by(DocumentProcessingJob.created_at.desc())
        )
        status = job.status if job else "missing"
        extraction = None
        if job is not None:
            extraction = session.scalar(
                select(DocumentExtraction).where(
                    DocumentExtraction.workspace_id == workspace_id,
                    DocumentExtraction.document_id == document.id,
                    DocumentExtraction.processing_job_id == job.id,
                )
            )
        if job is not None:
            pages = list(session.scalars(
                select(DocumentPage).where(
                    DocumentPage.workspace_id == workspace_id,
                    DocumentPage.document_id == document.id,
                    DocumentPage.processing_job_id == job.id,
                )
            ))
            page_texts.update({
                (page.document_id, page.page_number): page.extracted_text
                for page in pages
            })
        extraction_data = extraction.extraction_data if extraction is not None else None
        doc_inputs.append({
            "id": document.id,
            "case_id": run.case_id,
            "sha256_hash": document.sha256_hash,
            "processing_status": status,
            "processing_job_id": job.id if job else None,
            "extraction_id": extraction.id if extraction else None,
            "pipeline_version": job.pipeline_version if job else None,
            "input_checksum": job.input_checksum if job else None,
            "extraction_data": extraction_data,
        })
    evidence = create_evidence_snapshot(
        run.case_id,
        doc_inputs,
        inventory_complete=bool(documents),
        page_texts=page_texts,
    )
    facts = normalize_facts(claim, evidence)
    comparison = compare_facts(facts)

    policies = list(session.scalars(
        select(Policy)
        .where(
            Policy.workspace_id == workspace_id,
            Policy.category == claim.category,
        )
        .order_by(Policy.id)
    ))
    candidates: list[PolicyEffectiveInterval] = []
    lifecycle_selection_errors = []
    for policy in policies:
        try:
            intervals = verify_policy_projection_for_workspace(
                session, workspace_id, policy.id
            )
        except AppError as error:
            lifecycle_selection_errors.append({
                "policy_id": str(policy.id),
                "error_code": error.code,
            })
            continue
        candidates.extend(
            interval for interval in intervals
            if interval.effective_from <= claim.expense_date
            and (
                interval.effective_until is None
                or claim.expense_date <= interval.effective_until
            )
        )
    policy_selection_unique = (
        len(candidates) == 1 and not lifecycle_selection_errors
    )

    rule_configs = []
    policy_rule_provenance = []
    policy_clause_provenance: dict[str, dict] = {}
    for interval in candidates:
        for rule in session.scalars(
            select(PolicyRule).where(
                PolicyRule.workspace_id == workspace_id,
                PolicyRule.policy_version_id == interval.version_id,
                PolicyRule.rule_format == "canonical_ast",
            ).order_by(PolicyRule.priority, PolicyRule.rule_code)
        ):
            clause_links = list(session.scalars(
                select(PolicyRuleClause).where(
                    PolicyRuleClause.workspace_id == workspace_id,
                    PolicyRuleClause.policy_version_id == interval.version_id,
                    PolicyRuleClause.rule_id == rule.id,
                ).order_by(PolicyRuleClause.clause_id, PolicyRuleClause.link_role)
            ))
            link_provenance = []
            for link in clause_links:
                clause = session.scalar(
                    select(PolicyClause).where(
                        PolicyClause.workspace_id == workspace_id,
                        PolicyClause.policy_version_id == interval.version_id,
                        PolicyClause.id == link.clause_id,
                    )
                )
                if clause is None:
                    continue
                source_document = session.scalar(
                    select(Document).where(
                        Document.workspace_id == workspace_id,
                        Document.id == clause.source_document_id,
                    )
                )
                policy_clause_provenance[str(clause.id)] = {
                    "clause_id": str(clause.id),
                    "policy_version_id": str(clause.policy_version_id),
                    "clause_code": clause.clause_code,
                    "source_document_id": str(clause.source_document_id),
                    "source_document_sha256_hash": (
                        source_document.sha256_hash if source_document else None
                    ),
                    "document_checksum": clause.document_checksum,
                    "processing_job_id": (
                        str(clause.processing_job_id)
                        if clause.processing_job_id else None
                    ),
                    "extraction_id": (
                        str(clause.extraction_id) if clause.extraction_id else None
                    ),
                    "source_snapshot_hash": clause.source_snapshot_hash,
                    "page_number": clause.page_number,
                    "sheet_name": clause.sheet_name,
                    "cell_reference": clause.cell_reference,
                    "character_start": clause.character_start,
                    "character_end": clause.character_end,
                    "excerpt": clause.excerpt,
                    "excerpt_hash": clause.excerpt_hash,
                }
                link_provenance.append({
                    "clause_id": str(link.clause_id),
                    "link_role": link.link_role,
                    "content_hash": link.content_hash,
                })
            rule_configs.append({
                "rule_id": str(rule.id),
                "rule_code": rule.rule_code,
                "policy_version_id": str(interval.version_id),
                "configuration": rule.rule_configuration,
                "clause_ids": tuple(item["clause_id"] for item in link_provenance),
            })
            policy_rule_provenance.append({
                "rule_id": str(rule.id),
                "rule_code": rule.rule_code,
                "title": rule.title,
                "description": rule.description,
                "policy_id": str(interval.policy_id),
                "policy_version_id": str(interval.version_id),
                "rule_format": rule.rule_format,
                "rule_configuration": rule.rule_configuration,
                "clause_links": link_provenance,
            })

    context = EvaluationContext(
        inventory_complete=True,
        unique_historical_policy_selection=policy_selection_unique,
    )
    rule_results = evaluate_rules(rule_configs, facts, context=context, comparison=comparison)
    calculations = _receipt_reconciliation_calculations(facts)
    outcome = reduce_outcome(
        rule_results,
        calculations=calculations,
        verification_passed=None,
        policy_selection_unique=policy_selection_unique,
        fact_comparison=comparison,
        context=context,
    )

    snapshot = {
        "snapshot_schema_version": "ruletrace-reasoning-snapshot/1.0",
        "workspace_id": str(workspace_id),
        "case_id": str(run.case_id),
        "case_version": run.case_version,
        "claim": claim.model_dump(mode="json"),
        "evidence": evidence.model_dump(mode="json"),
        "facts": [fact.model_dump(mode="json") for fact in facts],
        "policy_candidates": [
            {
                "policy_id": str(interval.policy_id),
                "version_id": str(interval.version_id),
                "scope_key": interval.scope_key,
                "effective_from": interval.effective_from.isoformat(),
                "effective_until": interval.effective_until.isoformat() if interval.effective_until else None,
                "history_hash": interval.history_hash,
                "source_event_ids": [str(item) for item in interval.source_event_ids],
                "last_event_sequence": interval.last_event_sequence,
            }
            for interval in candidates
        ],
        "lifecycle_selection_errors": lifecycle_selection_errors,
        "rule_ids": tuple(item["rule_id"] for item in rule_configs),
        "policy_rules": policy_rule_provenance,
        "policy_clauses": [
            policy_clause_provenance[key]
            for key in sorted(policy_clause_provenance)
        ],
        "rule_results": [item.model_dump(mode="json") for item in rule_results],
        "calculations": [
            item.model_dump(mode="json") for item in calculations
        ],
        "outcome": outcome.model_dump(mode="json"),
        "engine_version": run.engine_version,
        "normalizer_version": run.normalizer_version,
        "evaluator_version": run.evaluator_version,
        "currency_registry_version": run.currency_registry_version,
        "actor": None,
        "captured_at": datetime.now(UTC).isoformat(),
    }
    verification_input_hash = snapshot_hash(snapshot)

    relational_facts = tuple({
        "fact_id": str(fact.fact_id),
        "field": fact.field,
        "normalized_value": fact.normalized_value,
    } for fact in facts)
    relational_rule_results = tuple({
        "rule_id": result.rule_id,
        "outcome": result.outcome,
    } for result in rule_results)
    verifier_state, checks = independent_verification(
        snapshot=snapshot,
        rule_results=rule_results,
        calculations=calculations,
        snapshot_hash=verification_input_hash,
        relational_facts=relational_facts,
        relational_rule_results=relational_rule_results,
    )
    snapshot["verifier"] = {
        "verifier_version": "independent-verifier/1.0",
        "state": verifier_state,
        "checks": checks,
    }
    canonical_hash = snapshot_hash(snapshot)

    if verifier_state != "passed":
        verification_passed = False
    else:
        verification_passed = True
    outcome = reduce_outcome(
        rule_results,
        calculations=calculations,
        verification_passed=verification_passed,
        policy_selection_unique=policy_selection_unique,
        fact_comparison=comparison,
        context=context,
    )
    snapshot["outcome"] = outcome.model_dump(mode="json")
    canonical_hash = snapshot_hash(snapshot)
    run.status = "completed"
    run.outcome = outcome.outcome
    run.reason_codes = list(outcome.reason_codes)
    run.snapshot_json = snapshot
    run.snapshot_hash = canonical_hash
    run.verification_state = verifier_state
    run.completed_at = datetime.now(UTC)

    for fact in facts:
        session.add(ReasoningFactRow(
            workspace_id=workspace_id,
            run_id=run.id,
            fact_id=fact.fact_id,
            field=fact.field,
            raw_value=fact.raw_value,
            normalized_value=fact.normalized_value,
            source_kind=fact.source_type,
            source_id=fact.source_id,
            document_id=fact.document_id,
            page_number=fact.page_number,
            source_quote=fact.source_quote,
            character_start=fact.character_start,
            character_end=fact.character_end,
            extraction_status=fact.extraction_status,
            conflict_group_id=fact.conflict_group_id,
        ))
    for result in rule_results:
        session.add(ReasoningRuleResult(
            workspace_id=workspace_id,
            run_id=run.id,
            rule_id=result.rule_id,
            policy_version_id=result.policy_version_id,
            rule_snapshot=result.model_dump(mode="json"),
            outcome=result.outcome,
            fact_ids=[str(item) for item in result.fact_ids],
            clause_ids=list(result.clause_ids),
            reason_codes=list(result.reason_codes),
        ))
    session.add(ReasoningVerification(
        workspace_id=workspace_id,
        run_id=run.id,
        attempt_id=uuid4(),
        verifier_version="independent-verifier/1.0",
        input_snapshot_hash=verification_input_hash,
        state=verifier_state,
        check_results=checks,
    ))
    session.commit()
    session.refresh(run)
    return run
