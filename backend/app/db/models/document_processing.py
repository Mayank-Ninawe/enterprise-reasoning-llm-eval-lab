from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from ..base import Base


class DocumentProcessingJob(Base):
    __tablename__ = "document_processing_jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["documents.workspace_id", "documents.id"],
            name="fk_dp_jobs_document",
        ),
        CheckConstraint(
            "status in ('queued', 'processing', 'retry_wait', 'succeeded', 'partial', 'failed')",
            name="valid_status",
        ),
        CheckConstraint("attempt_count >= 0 and maximum_attempts > 0", name="valid_attempts"),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint(
            "workspace_id", "id",
        ),
        Index(
            "uq_document_processing_active_document",
            "workspace_id",
            "document_id",
            unique=True,
            postgresql_where=text("status in ('queued', 'processing', 'retry_wait')"),
            sqlite_where=text("status in ('queued', 'processing', 'retry_wait')"),
        ),
        Index("ix_document_processing_jobs_claim", "status", "next_attempt_at", "created_at"),
        Index("ix_document_processing_jobs_workspace_document", "workspace_id", "document_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    maximum_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    pipeline_version: Mapped[str] = mapped_column(String(40), nullable=False)
    input_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    worker_id: Mapped[str | None] = mapped_column(String(120))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(String(300))


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["documents.workspace_id", "documents.id"],
            name="fk_dp_pages_document",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "processing_job_id"],
            ["document_processing_jobs.workspace_id", "document_processing_jobs.id"],
            name="fk_dp_pages_job",
        ),
        UniqueConstraint("workspace_id", "processing_job_id", "page_number"),
        CheckConstraint("page_number > 0", name="positive_page_number"),
        Index("ix_document_pages_workspace_document", "workspace_id", "document_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    processing_job_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(30), nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    page_metadata: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ocr_engine: Mapped[str | None] = mapped_column(String(100))
    ocr_engine_version: Mapped[str | None] = mapped_column(String(40))
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DocumentExtraction(Base):
    __tablename__ = "document_extractions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["documents.workspace_id", "documents.id"],
            name="fk_dp_extract_document",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "processing_job_id"],
            ["document_processing_jobs.workspace_id", "document_processing_jobs.id"],
            name="fk_dp_extract_job",
        ),
        UniqueConstraint("workspace_id", "processing_job_id"),
        CheckConstraint("status in ('succeeded', 'partial')", name="valid_status"),
        Index("ix_document_extractions_workspace_document", "workspace_id", "document_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    processing_job_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    document_type: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    extraction_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    validation_results: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    pipeline_version: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
