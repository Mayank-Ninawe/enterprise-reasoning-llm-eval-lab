"""document_processing

Revision ID: c51a7d9042ef
Revises: 33ba9183482c
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c51a7d9042ef"
down_revision: str | None = "33ba9183482c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.create_unique_constraint(
            "uq_documents_workspace_id_id", ["workspace_id", "id"]
        )
    op.create_table(
        "document_processing_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("maximum_attempts", sa.Integer(), nullable=False),
        sa.Column("pipeline_version", sa.String(length=40), nullable=False),
        sa.Column("input_checksum", sa.String(length=64), nullable=False),
        sa.Column("worker_id", sa.String(length=120), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.String(length=300), nullable=True),
        sa.CheckConstraint(
            "status in ('queued', 'processing', 'retry_wait', 'succeeded', 'partial', 'failed')",
            name="ck_document_processing_jobs_valid_status",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0 and maximum_attempts > 0",
            name="ck_document_processing_jobs_valid_attempts",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["documents.workspace_id", "documents.id"],
            name="fk_dp_jobs_document",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_processing_jobs"),
        sa.UniqueConstraint(
            "workspace_id", "id", name="uq_document_processing_jobs_workspace_id_id"
        ),
    )
    op.create_index(
        "ix_document_processing_jobs_claim",
        "document_processing_jobs",
        ["status", "next_attempt_at", "created_at"],
    )
    op.create_index(
        "ix_document_processing_jobs_workspace_document",
        "document_processing_jobs",
        ["workspace_id", "document_id"],
    )
    op.create_index(
        "uq_document_processing_active_document",
        "document_processing_jobs",
        ["workspace_id", "document_id"],
        unique=True,
        postgresql_where=sa.text("status in ('queued', 'processing', 'retry_wait')"),
        sqlite_where=sa.text("status in ('queued', 'processing', 'retry_wait')"),
    )
    op.create_table(
        "document_pages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("processing_job_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("extraction_method", sa.String(length=30), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("page_metadata", sa.JSON(), nullable=False),
        sa.Column("ocr_engine", sa.String(length=100), nullable=True),
        sa.Column("ocr_engine_version", sa.String(length=40), nullable=True),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["documents.workspace_id", "documents.id"],
            name="fk_dp_pages_document",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "processing_job_id"],
            ["document_processing_jobs.workspace_id", "document_processing_jobs.id"],
            name="fk_dp_pages_job",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_pages"),
        sa.CheckConstraint("page_number > 0", name="ck_document_pages_positive_page_number"),
        sa.UniqueConstraint(
            "workspace_id",
            "processing_job_id",
            "page_number",
            name="uq_dp_pages_job_page",
        ),
    )
    op.create_index(
        "ix_document_pages_workspace_document",
        "document_pages",
        ["workspace_id", "document_id"],
    )
    op.create_table(
        "document_extractions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("processing_job_id", sa.Uuid(), nullable=False),
        sa.Column("schema_version", sa.String(length=20), nullable=False),
        sa.Column("document_type", sa.String(length=40), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("extraction_data", sa.JSON(), nullable=False),
        sa.Column("validation_results", sa.JSON(), nullable=False),
        sa.Column("pipeline_version", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["documents.workspace_id", "documents.id"],
            name="fk_dp_extract_document",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "processing_job_id"],
            ["document_processing_jobs.workspace_id", "document_processing_jobs.id"],
            name="fk_dp_extract_job",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_extractions"),
        sa.CheckConstraint(
            "status in ('succeeded', 'partial')",
            name="ck_document_extractions_valid_status",
        ),
        sa.UniqueConstraint(
            "workspace_id",
            "processing_job_id",
            name="uq_dp_extract_job",
        ),
    )
    op.create_index(
        "ix_document_extractions_workspace_document",
        "document_extractions",
        ["workspace_id", "document_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_document_extractions_workspace_document",
        table_name="document_extractions",
    )
    op.drop_table("document_extractions")
    op.drop_index("ix_document_pages_workspace_document", table_name="document_pages")
    op.drop_table("document_pages")
    op.drop_index(
        "uq_document_processing_active_document",
        table_name="document_processing_jobs",
    )
    op.drop_index(
        "ix_document_processing_jobs_workspace_document",
        table_name="document_processing_jobs",
    )
    op.drop_index("ix_document_processing_jobs_claim", table_name="document_processing_jobs")
    op.drop_table("document_processing_jobs")
    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint("uq_documents_workspace_id_id", type_="unique")
