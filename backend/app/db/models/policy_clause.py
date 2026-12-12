from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from ..base import Base


class PolicyClause(Base):
    __tablename__ = "policy_clauses"
    __table_args__ = (
        UniqueConstraint("workspace_id", "policy_version_id", "id"),
        UniqueConstraint("workspace_id", "policy_version_id", "clause_code"),
        ForeignKeyConstraint(
            ["workspace_id", "policy_version_id"],
            ["policy_versions.workspace_id", "policy_versions.id"],
        ),
        ForeignKeyConstraint(
            ["workspace_id", "source_document_id"],
            ["documents.workspace_id", "documents.id"],
        ),
        Index("ix_policy_clauses_workspace_version", "workspace_id", "policy_version_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    policy_version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    clause_code: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str | None] = mapped_column(String(200))
    source_document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    extraction_id: Mapped[UUID | None] = mapped_column(Uuid)
    processing_job_id: Mapped[UUID | None] = mapped_column(Uuid)
    document_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer)
    sheet_name: Mapped[str | None] = mapped_column(String(160))
    cell_reference: Mapped[str | None] = mapped_column(String(40))
    character_start: Mapped[int | None] = mapped_column(Integer)
    character_end: Mapped[int | None] = mapped_column(Integer)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    excerpt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PolicyRuleClause(Base):
    __tablename__ = "policy_rule_clauses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "policy_version_id", "rule_id"],
            ["policy_rules.workspace_id", "policy_rules.policy_version_id", "policy_rules.id"],
        ),
        ForeignKeyConstraint(
            ["workspace_id", "policy_version_id", "clause_id"],
            ["policy_clauses.workspace_id", "policy_clauses.policy_version_id", "policy_clauses.id"],
        ),
        UniqueConstraint(
            "workspace_id", "policy_version_id", "rule_id", "clause_id", "link_role"
        ),
        CheckConstraint("link_role in ('supporting', 'exception', 'scope')", name="valid_link_role"),
        Index("ix_policy_rule_clauses_lookup", "workspace_id", "policy_version_id", "clause_id", "rule_id"),
    )

    workspace_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    policy_version_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    rule_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    clause_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    link_role: Mapped[str] = mapped_column(String(20), primary_key=True)
    association_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
