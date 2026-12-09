from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from backend.app.db.models import (
    Case,
    Document,
    DocumentExtraction,
    DocumentPage,
    DocumentProcessingJob,
    Workspace,
    WorkspaceMember,
)
from backend.app.repositories.document_processing_repository import (
    DocumentProcessingRepository,
)


def test_postgres_claim_is_exclusive_and_expired_lease_is_recovered(postgres_test_engine):
    factory = sessionmaker(
        bind=postgres_test_engine, autoflush=False, expire_on_commit=False
    )
    workspace_id = uuid4()
    case_id = uuid4()
    document_id = uuid4()
    job_id = uuid4()
    subject = f"phase4-{uuid4()}"
    try:
        with factory() as session:
            session.add(
                Workspace(
                    id=workspace_id,
                    name="Phase 4 Queue Test",
                    slug=f"phase4-{workspace_id}",
                )
            )
            session.flush()
            session.add(
                WorkspaceMember(
                    workspace_id=workspace_id,
                    external_subject_id=subject,
                    role="owner",
                    status="active",
                )
            )
            session.flush()
            session.add(
                Case(
                    id=case_id,
                    workspace_id=workspace_id,
                    case_number="PHASE4-QUEUE",
                    title="Queue integration",
                    status="draft",
                    created_by=subject,
                    updated_by=subject,
                    version=1,
                )
            )
            session.flush()
            document = Document(
                id=document_id,
                workspace_id=workspace_id,
                case_id=case_id,
                policy_version_id=None,
                original_filename="test.pdf",
                safe_display_filename="test.pdf",
                storage_key=f"{workspace_id}/case/{case_id}/{document_id}.bin",
                content_type_detected="application/pdf",
                file_extension=".pdf",
                file_size_bytes=12,
                sha256_hash="b" * 64,
                category="invoice_receipt",
                storage_status="stored",
                malware_scan_status="not_scanned",
                uploaded_by=subject,
            )
            session.add(document)
            session.flush()
            session.add(
                DocumentProcessingJob(
                    id=job_id,
                    workspace_id=workspace_id,
                    document_id=document_id,
                    status="queued",
                    attempt_count=0,
                    maximum_attempts=3,
                    pipeline_version="phase4-v1",
                    input_checksum="b" * 64,
                )
            )
            session.commit()

        with factory() as session:
            unrelated_jobs = list(
                session.scalars(
                    select(DocumentProcessingJob.id).where(
                        DocumentProcessingJob.id != job_id
                    )
                )
            )
        assert unrelated_jobs == []

        def claim(worker_id: str):
            with factory() as session:
                job = DocumentProcessingRepository.claim_next_job(
                    session, worker_id=worker_id, lease_seconds=900
                )
                return job.id if job else None

        with ThreadPoolExecutor(max_workers=2) as pool:
            claimed = list(pool.map(claim, ["worker-a", "worker-b"]))
        assert claimed.count(job_id) == 1
        assert claimed.count(None) == 1

        with factory() as session:
            job = session.scalar(
                select(DocumentProcessingJob).where(
                    DocumentProcessingJob.workspace_id == workspace_id,
                    DocumentProcessingJob.id == job_id,
                )
            )
            job.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            session.commit()

        recovered = claim("worker-recovered")
        assert recovered == job_id
        with factory() as session:
            job = session.scalar(
                select(DocumentProcessingJob).where(
                    DocumentProcessingJob.workspace_id == workspace_id,
                    DocumentProcessingJob.id == job_id,
                )
            )
            assert job.status == "processing"
            assert job.worker_id == "worker-recovered"
            assert job.attempt_count == 2
    finally:
        with factory() as session:
            session.execute(
                delete(DocumentExtraction).where(
                    DocumentExtraction.workspace_id == workspace_id
                )
            )
            session.execute(
                delete(DocumentPage).where(DocumentPage.workspace_id == workspace_id)
            )
            session.execute(
                delete(DocumentProcessingJob).where(
                    DocumentProcessingJob.workspace_id == workspace_id
                )
            )
            session.execute(
                delete(Document).where(Document.workspace_id == workspace_id)
            )
            session.execute(
                delete(Case).where(Case.workspace_id == workspace_id)
            )
            session.execute(
                delete(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace_id
                )
            )
            session.execute(delete(Workspace).where(Workspace.id == workspace_id))
            session.commit()
