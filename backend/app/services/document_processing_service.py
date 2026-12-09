from uuid import UUID

from sqlalchemy.orm import Session

from ..core.auth import Principal
from ..core.config import Settings
from ..core.exceptions import AppError
from ..repositories.document_processing_repository import DocumentProcessingRepository
from ..repositories.document_repository import DocumentRepository
from .document_processing.dispatcher import PIPELINE_VERSION


def _owned_document(session: Session, principal: Principal, document_id: UUID):
    document = DocumentRepository.get_for_workspace(
        session, principal.workspace_id, document_id
    )
    if document is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    return document


def get_processing_status(
    session: Session, principal: Principal, document_id: UUID
):
    _owned_document(session, principal, document_id)
    job = DocumentProcessingRepository.get_latest_job(
        session, principal.workspace_id, document_id
    )
    if job is None:
        raise AppError(404, "PROCESSING_NOT_FOUND", "No processing job was found.")
    pages = DocumentProcessingRepository.list_pages(
        session, principal.workspace_id, job.id
    )
    engine = next((page.ocr_engine for page in pages if page.ocr_engine), None)
    return job, len(pages), engine


def get_document_extraction(
    session: Session, principal: Principal, document_id: UUID
):
    _owned_document(session, principal, document_id)
    extraction = DocumentProcessingRepository.get_latest_extraction(
        session, principal.workspace_id, document_id
    )
    if extraction is None:
        raise AppError(409, "EXTRACTION_NOT_READY", "Document extraction is not available yet.")
    return extraction


def request_processing(
    session: Session,
    principal: Principal,
    settings: Settings,
    document_id: UUID,
    *,
    retry_failed: bool,
    reprocess: bool,
):
    document = _owned_document(session, principal, document_id)
    if document.storage_status != "stored" or document.deleted_at is not None:
        raise AppError(409, "DOCUMENT_UNAVAILABLE", "The document is not available for processing.")
    if retry_failed and reprocess:
        raise AppError(422, "INVALID_PROCESS_REQUEST", "Choose either retry or reprocess.")
    try:
        job, _created = DocumentProcessingRepository.request_retry(
            session,
            workspace_id=principal.workspace_id,
            document_id=document_id,
            maximum_attempts=settings.document_processing_max_attempts,
            pipeline_version=PIPELINE_VERSION,
            retry_failed=retry_failed,
            reprocess=reprocess,
        )
    except LookupError as exc:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.") from exc

    if job.status in {"succeeded", "partial"} and not reprocess:
        raise AppError(
            409,
            "PROCESSING_ALREADY_COMPLETE",
            "The document has already been processed. Set reprocess to true to start a new run.",
        )
    if job.status == "failed" and not retry_failed:
        raise AppError(409, "RETRY_CONFIRMATION_REQUIRED", "Set retry_failed to true to retry this job.")
    return job
