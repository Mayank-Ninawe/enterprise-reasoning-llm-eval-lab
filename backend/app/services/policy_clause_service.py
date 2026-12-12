from __future__ import annotations

import hashlib
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.auth import Principal
from ..core.exceptions import AppError
from ..db.models import (
    Document,
    DocumentExtraction,
    DocumentPage,
    DocumentProcessingJob,
    PolicyClause,
    PolicyRule,
    PolicyRuleClause,
)
from ..repositories.policy_repository import PolicyRepository
from ..schemas.policy_clauses import PolicyClauseCreate


def create_policy_clause(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    version_id: UUID,
    payload: PolicyClauseCreate,
) -> PolicyClause:
    version = PolicyRepository.version(
        session, principal.workspace_id, policy_id, version_id, lock=True
    )
    if version is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if version.status != "draft":
        raise AppError(409, "POLICY_VERSION_NOT_DRAFT", "Published clauses are immutable.")

    document = session.scalar(
        select(Document).where(
            Document.workspace_id == principal.workspace_id,
            Document.id == payload.source_document_id,
            Document.policy_version_id == version_id,
        )
    )
    if document is None:
        raise AppError(422, "INVALID_POLICY_SOURCE_DOCUMENT", "The source document does not belong to this policy version.")

    job = session.scalar(
        select(DocumentProcessingJob).where(
            DocumentProcessingJob.workspace_id == principal.workspace_id,
            DocumentProcessingJob.document_id == document.id,
        ).order_by(DocumentProcessingJob.created_at.desc())
    )
    if job is None or job.status not in {"succeeded", "partial"}:
        raise AppError(422, "POLICY_SOURCE_NOT_READY", "The source extraction is unavailable.")
    extraction = session.scalar(
        select(DocumentExtraction).where(
            DocumentExtraction.workspace_id == principal.workspace_id,
            DocumentExtraction.processing_job_id == job.id,
            DocumentExtraction.document_id == document.id,
        )
    )
    if extraction is None:
        raise AppError(422, "POLICY_SOURCE_NOT_READY", "The source extraction is unavailable.")
    if payload.extraction_id is not None and payload.extraction_id != extraction.id:
        raise AppError(422, "POLICY_SOURCE_EXTRACTION_MISMATCH", "The extraction is not the exact source snapshot.")
    if payload.processing_job_id is not None and payload.processing_job_id != job.id:
        raise AppError(422, "POLICY_SOURCE_JOB_MISMATCH", "The processing job is not the exact source snapshot.")

    source_text: str | None = None
    source_hash = hashlib.sha256(
        f"{document.sha256_hash}:{job.id}:{extraction.id}".encode()
    ).hexdigest()
    if payload.page_number is not None:
        page = session.scalar(
            select(DocumentPage).where(
                DocumentPage.workspace_id == principal.workspace_id,
                DocumentPage.document_id == document.id,
                DocumentPage.processing_job_id == job.id,
                DocumentPage.page_number == payload.page_number,
            )
        )
        if page is None:
            raise AppError(422, "INVALID_POLICY_SOURCE_PAGE", "The referenced page does not exist.")
        source_text = page.extracted_text
    elif payload.sheet_name is not None or payload.cell_reference is not None:
        source_text = str(extraction.extraction_data)

    if source_text is not None:
        if payload.character_start is not None or payload.character_end is not None:
            if payload.character_start is None or payload.character_end is None:
                raise AppError(422, "INVALID_SOURCE_OFFSETS", "Both character offsets are required.")
            if payload.character_start >= payload.character_end:
                raise AppError(422, "INVALID_SOURCE_OFFSETS", "The source offset range is invalid.")
            quoted = source_text[payload.character_start:payload.character_end]
            if quoted != payload.excerpt:
                raise AppError(422, "SOURCE_EXCERPT_MISMATCH", "The excerpt does not exactly match the source text.")
        elif payload.excerpt not in source_text:
            raise AppError(422, "SOURCE_EXCERPT_MISMATCH", "The excerpt does not exactly match the source text.")

    excerpt_hash = hashlib.sha256(payload.excerpt.encode("utf-8")).hexdigest()
    existing = session.scalar(
        select(PolicyClause).where(
            PolicyClause.workspace_id == principal.workspace_id,
            PolicyClause.policy_version_id == version_id,
            PolicyClause.clause_code == payload.clause_code,
        )
    )
    if existing is not None:
        raise AppError(409, "DUPLICATE_CLAUSE_CODE", "A clause with this code already exists.")

    clause = PolicyClause(
        workspace_id=principal.workspace_id,
        policy_version_id=version_id,
        clause_code=payload.clause_code,
        title=payload.title,
        source_document_id=document.id,
        extraction_id=payload.extraction_id or extraction.id,
        processing_job_id=payload.processing_job_id or job.id,
        document_checksum=document.sha256_hash,
        page_number=payload.page_number,
        sheet_name=payload.sheet_name,
        cell_reference=payload.cell_reference,
        character_start=payload.character_start,
        character_end=payload.character_end,
        excerpt=payload.excerpt,
        excerpt_hash=excerpt_hash,
        source_snapshot_hash=source_hash,
    )
    session.add(clause)
    session.commit()
    session.refresh(clause)
    return clause


def link_policy_rule_clause(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    version_id: UUID,
    rule_id: UUID,
    clause_id: UUID,
    link_role: str,
) -> PolicyRuleClause:
    version = PolicyRepository.version(session, principal.workspace_id, policy_id, version_id)
    if version is None or version.status != "draft":
        raise AppError(404 if version is None else 409, "NOT_FOUND" if version is None else "POLICY_VERSION_NOT_DRAFT",
                      "The requested resource was not found." if version is None else "Rule-clause links are draft-only.")
    rule = session.scalar(
        select(PolicyRule).where(
            PolicyRule.workspace_id == principal.workspace_id,
            PolicyRule.policy_version_id == version_id,
            PolicyRule.id == rule_id,
        )
    )
    clause = session.scalar(
        select(PolicyClause).where(
            PolicyClause.workspace_id == principal.workspace_id,
            PolicyClause.policy_version_id == version_id,
            PolicyClause.id == clause_id,
        )
    )
    if rule is None or clause is None:
        raise AppError(404, "NOT_FOUND", "The rule or clause was not found.")
    content = f"{rule_id}:{clause_id}:{link_role}:{rule.rule_configuration}"
    link = PolicyRuleClause(
        workspace_id=principal.workspace_id,
        policy_version_id=version_id,
        rule_id=rule_id,
        clause_id=clause_id,
        link_role=link_role,
        content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
    )
    session.merge(link)
    session.commit()
    return link
