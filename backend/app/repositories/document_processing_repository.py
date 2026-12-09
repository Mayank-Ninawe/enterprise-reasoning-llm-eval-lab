from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import (
    Document,
    DocumentExtraction,
    DocumentPage,
    DocumentProcessingJob,
)

ACTIVE_STATUSES = {"queued", "processing", "retry_wait"}
TERMINAL_STATUSES = {"succeeded", "partial", "failed"}


class DocumentProcessingRepository:
    @staticmethod
    def enqueue(
        session: Session,
        *,
        workspace_id: UUID,
        document: Document,
        maximum_attempts: int,
        pipeline_version: str,
    ) -> DocumentProcessingJob:
        existing = session.scalar(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.workspace_id == workspace_id,
                DocumentProcessingJob.document_id == document.id,
                DocumentProcessingJob.status.in_(ACTIVE_STATUSES),
            )
            .with_for_update()
        )
        if existing is not None:
            return existing
        job = DocumentProcessingJob(
            id=uuid4(),
            workspace_id=workspace_id,
            document_id=document.id,
            status="queued",
            attempt_count=0,
            maximum_attempts=maximum_attempts,
            pipeline_version=pipeline_version,
            input_checksum=document.sha256_hash,
        )
        session.add(job)
        return job

    @staticmethod
    def get_latest_job(
        session: Session, workspace_id: UUID, document_id: UUID
    ) -> DocumentProcessingJob | None:
        return session.scalar(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.workspace_id == workspace_id,
                DocumentProcessingJob.document_id == document_id,
            )
            .order_by(DocumentProcessingJob.created_at.desc(), DocumentProcessingJob.id.desc())
            .limit(1)
        )

    @staticmethod
    def get_latest_extraction(
        session: Session, workspace_id: UUID, document_id: UUID
    ) -> DocumentExtraction | None:
        return session.scalar(
            select(DocumentExtraction)
            .where(
                DocumentExtraction.workspace_id == workspace_id,
                DocumentExtraction.document_id == document_id,
            )
            .order_by(DocumentExtraction.created_at.desc(), DocumentExtraction.id.desc())
            .limit(1)
        )

    @staticmethod
    def list_pages(
        session: Session, workspace_id: UUID, processing_job_id: UUID
    ) -> list[DocumentPage]:
        return list(
            session.scalars(
                select(DocumentPage)
                .where(
                    DocumentPage.workspace_id == workspace_id,
                    DocumentPage.processing_job_id == processing_job_id,
                )
                .order_by(DocumentPage.page_number)
            )
        )

    @staticmethod
    def claim_next_job(
        session: Session, *, worker_id: str, lease_seconds: int
    ) -> DocumentProcessingJob | None:
        now = datetime.now(UTC)
        expired = list(
            session.scalars(
                select(DocumentProcessingJob)
                .where(
                    DocumentProcessingJob.status == "processing",
                    DocumentProcessingJob.lease_expires_at < now,
                )
                .with_for_update(skip_locked=True)
            )
        )
        for job in expired:
            job.worker_id = None
            job.lease_expires_at = None
            if job.attempt_count >= job.maximum_attempts:
                job.status = "failed"
                job.completed_at = now
                job.error_code = "WORKER_LEASE_EXPIRED"
                job.error_message = "The worker lease expired after the retry limit."
            else:
                job.status = "retry_wait"
                job.next_attempt_at = now
                job.error_code = "WORKER_LEASE_EXPIRED"
                job.error_message = "The interrupted processing attempt will be retried."
        if expired:
            session.flush()

        statement = (
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.status.in_({"queued", "retry_wait"}),
                DocumentProcessingJob.next_attempt_at <= now,
            )
            .order_by(DocumentProcessingJob.created_at, DocumentProcessingJob.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = session.scalar(statement)
        if job is None:
            session.commit()
            return None
        job.status = "processing"
        job.attempt_count += 1
        job.worker_id = worker_id
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        job.started_at = job.started_at or now
        job.completed_at = None
        job.error_code = None
        job.error_message = None
        session.commit()
        session.refresh(job)
        return job

    @staticmethod
    def save_result(
        session: Session,
        *,
        workspace_id: UUID,
        job_id: UUID,
        worker_id: str,
        attempt_count: int,
        pages,
        extraction: dict,
        validation_results: list[dict],
        pipeline_version: str,
        warnings: tuple[str, ...],
    ) -> bool:
        job = session.scalar(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.workspace_id == workspace_id,
                DocumentProcessingJob.id == job_id,
            )
            .with_for_update()
        )
        if (
            job is None
            or job.status != "processing"
            or job.worker_id != worker_id
            or job.attempt_count != attempt_count
        ):
            session.rollback()
            return False
        for index, page in enumerate(pages, start=1):
            session.add(
                DocumentPage(
                    workspace_id=workspace_id,
                    document_id=job.document_id,
                    processing_job_id=job.id,
                    page_number=index,
                    extraction_method=page.extraction_method,
                    extracted_text=page.extracted_text,
                    page_metadata=page.metadata,
                    ocr_engine=page.ocr_engine,
                    ocr_engine_version=page.ocr_engine_version,
                )
            )
        extraction_status = "partial" if warnings else "succeeded"
        session.add(
            DocumentExtraction(
                workspace_id=workspace_id,
                document_id=job.document_id,
                processing_job_id=job.id,
                schema_version=extraction["schema_version"],
                document_type=extraction.get("document_type"),
                status=extraction_status,
                extraction_data=extraction,
                validation_results=validation_results,
                pipeline_version=pipeline_version,
            )
        )
        job.status = extraction_status
        job.completed_at = datetime.now(UTC)
        job.worker_id = None
        job.lease_expires_at = None
        job.error_code = None
        job.error_message = None
        session.commit()
        return True

    @staticmethod
    def mark_failure(
        session: Session,
        *,
        workspace_id: UUID,
        job_id: UUID,
        worker_id: str,
        attempt_count: int,
        error_code: str,
        safe_message: str,
        retryable: bool,
        retry_base_seconds: int,
    ) -> bool:
        job = session.scalar(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.workspace_id == workspace_id,
                DocumentProcessingJob.id == job_id,
            )
            .with_for_update()
        )
        if (
            job is None
            or job.status != "processing"
            or job.worker_id != worker_id
            or job.attempt_count != attempt_count
        ):
            session.rollback()
            return False
        now = datetime.now(UTC)
        job.error_code = error_code[:80]
        job.error_message = safe_message[:300]
        job.worker_id = None
        job.lease_expires_at = None
        if retryable and job.attempt_count < job.maximum_attempts:
            delay = min(retry_base_seconds * (2 ** max(0, job.attempt_count - 1)), 3600)
            job.status = "retry_wait"
            job.next_attempt_at = now + timedelta(seconds=delay)
        else:
            job.status = "failed"
            job.completed_at = now
        session.commit()
        return True

    @staticmethod
    def request_retry(
        session: Session,
        *,
        workspace_id: UUID,
        document_id: UUID,
        maximum_attempts: int,
        pipeline_version: str,
        retry_failed: bool,
        reprocess: bool,
    ) -> tuple[DocumentProcessingJob, bool]:
        existing = DocumentProcessingRepository.get_latest_job(
            session, workspace_id, document_id
        )
        if existing and existing.status in ACTIVE_STATUSES:
            return existing, False
        if existing and existing.status in {"succeeded", "partial"} and not reprocess:
            return existing, False
        if existing and existing.status == "failed" and not reprocess:
            if not retry_failed:
                return existing, False
            existing.status = "queued"
            existing.attempt_count = 0
            existing.maximum_attempts = maximum_attempts
            existing.next_attempt_at = datetime.now(UTC)
            existing.started_at = None
            existing.completed_at = None
            existing.error_code = None
            existing.error_message = None
            session.commit()
            return existing, True
        document = session.scalar(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.id == document_id,
                Document.deleted_at.is_(None),
                Document.storage_status == "stored",
            )
        )
        if document is None:
            raise LookupError("document not found")
        job = DocumentProcessingJob(
            id=uuid4(),
            workspace_id=workspace_id,
            document_id=document_id,
            status="queued",
            attempt_count=0,
            maximum_attempts=maximum_attempts,
            pipeline_version=pipeline_version,
            input_checksum=document.sha256_hash,
        )
        session.add(job)
        session.commit()
        return job, True
