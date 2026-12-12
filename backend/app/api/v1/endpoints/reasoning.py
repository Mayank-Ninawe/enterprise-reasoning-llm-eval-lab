from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ....core.auth import Principal, require_permission
from ....core.exceptions import AppError
from ....db.models import (
    Document,
    DocumentProcessingJob,
    PolicyClause,
    ReasoningRun,
    ReviewerAction,
)
from ....db.session import get_session
from ....repositories.case_repository import CaseRepository
from ....schemas.reasoning import (
    ReasoningRunRequest,
    ReasoningRunResponse,
    ReviewerActionRequest,
)
from ....services.audit_service import record_case_event
from ....services.policy_lifecycle_service import verify_policy_projection
from ....services.reasoning.runner import create_reasoning_run

router = APIRouter(prefix="/cases", tags=["reasoning"])

ReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]
RunPrincipal = Annotated[Principal, Depends(require_permission("reasoning:request"))]
ReviewPrincipal = Annotated[Principal, Depends(require_permission("reasoning:review"))]
DatabaseSession = Annotated[Session, Depends(get_session)]


@router.post("/{case_id}/policy-candidates")
def get_policy_candidates(
    case_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    case = CaseRepository.get(session, principal.workspace_id, case_id)
    if case is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    claim = CaseRepository.get_claim(session, principal.workspace_id, case_id)
    if claim is None:
        raise AppError(422, "CLAIM_REQUIRED", "A complete expense claim is required.")
    documents = list(session.scalars(
        select(Document).where(
            Document.workspace_id == principal.workspace_id,
            Document.case_id == case_id,
        )
    ))
    if not documents:
        raise AppError(422, "DOCUMENT_REQUIRED", "At least one supporting document is required.")
    blocking_statuses: list[str] = []
    for document in documents:
        job = session.scalar(
            select(DocumentProcessingJob).where(
                DocumentProcessingJob.workspace_id == principal.workspace_id,
                DocumentProcessingJob.document_id == document.id,
            ).order_by(DocumentProcessingJob.created_at.desc())
        )
        status = job.status if job else "missing"
        if status not in {"succeeded", "partial"}:
            blocking_statuses.append(status)
        elif status == "partial":
            blocking_statuses.append("partial")
    if blocking_statuses:
        raise AppError(
            409,
            "DOCUMENT_PROCESSING_NOT_READY",
            f"Document processing is not ready: {','.join(sorted(set(blocking_statuses)))}.",
        )

    matches = []
    from ....db.models import Policy
    for policy in session.scalars(
        select(Policy).where(
            Policy.workspace_id == principal.workspace_id,
            Policy.category == claim.category,
        )
    ):
        try:
            intervals = verify_policy_projection(session, principal, policy.id)
        except AppError:
            continue
        for interval in intervals:
            if interval.effective_from <= claim.expense_date and (
                interval.effective_until is None or claim.expense_date <= interval.effective_until
            ):
                clauses = list(session.scalars(
                    select(PolicyClause).where(
                        PolicyClause.workspace_id == principal.workspace_id,
                        PolicyClause.policy_version_id == interval.version_id,
                    )
                ))
                matches.append({
                    "policy_id": policy.id,
                    "version_id": interval.version_id,
                    "effective_from": interval.effective_from.isoformat(),
                    "effective_until": interval.effective_until.isoformat() if interval.effective_until else None,
                    "scope_key": interval.scope_key,
                    "history_hash": interval.history_hash,
                    "match_reasons": ["CATEGORY_MATCH", "EXPENSE_DATE_IN_INTERVAL", "VERIFIED_LIFECYCLE_SCOPE"],
                    "clauses": [
                        {
                            "clause_id": str(clause.id),
                            "excerpt": clause.excerpt,
                            "excerpt_hash": clause.excerpt_hash,
                            "document_id": str(clause.source_document_id),
                            "page_number": clause.page_number,
                            "cell_reference": clause.cell_reference,
                            "character_start": clause.character_start,
                            "character_end": clause.character_end,
                        }
                        for clause in clauses
                    ],
                })
    conflict = len({(str(item["policy_id"]), str(item["version_id"])) for item in matches}) > 1
    return {"data": {
        "candidates": matches,
        "missing_scope_facts": [],
        "conflict": conflict,
        "reason_codes": ["POLICY_CONFLICT"] if conflict else [],
    }}


@router.post("/{case_id}/reasoning-runs", status_code=202)
def request_reasoning_run(
    case_id: UUID,
    payload: ReasoningRunRequest,
    principal: RunPrincipal,
    session: DatabaseSession,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict:
    if not idempotency_key or len(idempotency_key) > 128:
        raise AppError(422, "IDEMPOTENCY_KEY_REQUIRED", "A bounded Idempotency-Key header is required.")
    case = CaseRepository.get(session, principal.workspace_id, case_id)
    if case is None or (principal.role == "submitter" and case.created_by != principal.subject_id):
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if case.status not in {"submitted", "awaiting_analysis"}:
        raise AppError(409, "CASE_NOT_SUBMITTED", "Only submitted cases can be evaluated.")
    if case.version != payload.expected_case_version:
        raise AppError(409, "VERSION_CONFLICT", "The case changed. Reload it before requesting reasoning.")
    claim = CaseRepository.get_claim(session, principal.workspace_id, case_id)
    if claim is None:
        raise AppError(422, "CLAIM_REQUIRED", "A complete expense claim is required.")
    documents = list(session.scalars(
        select(Document).where(
            Document.workspace_id == principal.workspace_id,
            Document.case_id == case_id,
        )
    ))
    if not documents:
        raise AppError(422, "DOCUMENT_REQUIRED", "At least one supporting document is required.")
    blocking_statuses: list[str] = []
    for document in documents:
        job = session.scalar(
            select(DocumentProcessingJob).where(
                DocumentProcessingJob.workspace_id == principal.workspace_id,
                DocumentProcessingJob.document_id == document.id,
            ).order_by(DocumentProcessingJob.created_at.desc())
        )
        status = job.status if job else "missing"
        if status not in {"succeeded", "partial"}:
            blocking_statuses.append(status)
    if blocking_statuses:
        raise AppError(
            409,
            "DOCUMENT_PROCESSING_NOT_READY",
            f"Document processing is not ready: {','.join(sorted(set(blocking_statuses)))}.",
        )

    run = create_reasoning_run(
        session,
        workspace_id=principal.workspace_id,
        case_id=case_id,
        case_version=case.version,
        idempotency_key=idempotency_key,
    )
    record_case_event(
        session,
        workspace_id=principal.workspace_id,
        case_id=case_id,
        actor_subject_id=principal.subject_id,
        event_type="reasoning.requested",
        metadata={"run_id": str(run.id)},
    )
    session.commit()
    return {"data": {"run_id": run.id, "status": "queued"}}


@router.get("/{case_id}/reasoning-runs/{run_id}")
def get_reasoning_run(
    case_id: UUID,
    run_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    case = CaseRepository.get(session, principal.workspace_id, case_id)
    if case is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    run = session.scalar(
        select(ReasoningRun).where(
            ReasoningRun.workspace_id == principal.workspace_id,
            ReasoningRun.case_id == case_id,
            ReasoningRun.id == run_id,
        )
    )
    if run is None:
        raise AppError(404, "NOT_FOUND", "The requested reasoning run was not found.")
    return {"data": ReasoningRunResponse(
        run_id=run.id,
        status=run.status,
        outcome=run.outcome,
        reason_codes=run.reason_codes,
        warnings=run.warnings,
        verification_state=run.verification_state,
        created_at=run.created_at,
    ).model_dump(mode="json")}


@router.get("/{case_id}/reasoning-runs/{run_id}/trace")
def get_reasoning_trace(
    case_id: UUID,
    run_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    run = session.scalar(
        select(ReasoningRun).where(
            ReasoningRun.workspace_id == principal.workspace_id,
            ReasoningRun.case_id == case_id,
            ReasoningRun.id == run_id,
        )
    )
    if run is None:
        raise AppError(404, "NOT_FOUND", "The requested reasoning run was not found.")
    if run.snapshot_json is None:
        raise AppError(409, "TRACE_NOT_AVAILABLE", "The immutable trace is not terminal yet.")
    return {"data": run.snapshot_json}


@router.post("/{case_id}/reasoning-runs/{run_id}/review-actions")
def add_reviewer_action(
    case_id: UUID,
    run_id: UUID,
    payload: ReviewerActionRequest,
    principal: ReviewPrincipal,
    session: DatabaseSession,
    request: Request,
) -> dict:
    run = session.scalar(
        select(ReasoningRun).where(
            ReasoningRun.workspace_id == principal.workspace_id,
            ReasoningRun.case_id == case_id,
            ReasoningRun.id == run_id,
        )
    )
    if run is None:
        raise AppError(404, "NOT_FOUND", "The requested reasoning run was not found.")
    action = ReviewerAction(
        workspace_id=principal.workspace_id,
        run_id=run.id,
        actor_subject_id=principal.subject_id,
        action=payload.action,
        rationale=payload.rationale,
        request_id=getattr(request.state, "request_id", "-"),
    )
    session.add(action)
    record_case_event(
        session,
        workspace_id=principal.workspace_id,
        case_id=case_id,
        actor_subject_id=principal.subject_id,
        event_type="reviewer.action_recorded",
        metadata={"run_id": str(run.id), "action": payload.action},
    )
    session.commit()
    session.refresh(action)
    return {"data": {
        "id": action.id,
        "action": action.action,
        "rationale": action.rationale,
        "created_at": action.created_at,
    }}
