from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from ..base import Base


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "(case_id is not null and policy_version_id is null) or "
            "(case_id is null and policy_version_id is not null)",
            name="exactly_one_parent",
        ),
        ForeignKeyConstraint(["workspace_id", "case_id"], ["cases.workspace_id", "cases.id"]),
        ForeignKeyConstraint(
            ["workspace_id", "policy_version_id"],
            ["policy_versions.workspace_id", "policy_versions.id"],
        ),
        Index("ix_documents_workspace_case", "workspace_id", "case_id"),
        Index("ix_documents_workspace_policy_version", "workspace_id", "policy_version_id"),
        Index("ix_documents_workspace_hash", "workspace_id", "sha256_hash"),
        ForeignKeyConstraint(
            ["workspace_id", "uploaded_by"],
            ["workspace_members.workspace_id", "workspace_members.external_subject_id"],
        ),
        CheckConstraint("file_size_bytes > 0", name="positive_file_size"),
        CheckConstraint(
            "storage_status in ('stored', 'delete_pending', 'deleted')",
            name="valid_storage_status",
        ),
        CheckConstraint(
            "malware_scan_status in ('not_scanned', 'clean', 'threat_detected', 'scan_failed')",
            name="valid_scan_status",
        ),
        UniqueConstraint("workspace_id", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    case_id: Mapped[UUID | None] = mapped_column(Uuid)
    policy_version_id: Mapped[UUID | None] = mapped_column(Uuid)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    safe_display_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    content_type_detected: Mapped[str] = mapped_column(String(100), nullable=False)
    declared_content_type: Mapped[str | None] = mapped_column(String(100))
    file_extension: Mapped[str] = mapped_column(String(10), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    storage_status: Mapped[str] = mapped_column(String(20), nullable=False, default="stored")
    malware_scan_status: Mapped[str] = mapped_column(String(20), nullable=False, default="not_scanned")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    uploaded_by: Mapped[str] = mapped_column(String(255), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))