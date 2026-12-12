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
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from ..base import Base


class ReasoningRun(Base):
    __tablename__ = "reasoning_runs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint("workspace_id", "case_id", "idempotency_key"),
        ForeignKeyConstraint(["workspace_id", "case_id"], ["cases.workspace_id", "cases.id"]),
        CheckConstraint("status in ('queued', 'running', 'completed', 'failed')", name="valid_status"),
        CheckConstraint("outcome is null or outcome in ('eligible', 'ineligible', 'needs_review')", name="valid_outcome"),
        Index("ix_reasoning_runs_workspace_case", "workspace_id", "case_id", "created_at"),
        Index("ix_reasoning_runs_queue", "status", "next_attempt_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    case_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    case_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    outcome: Mapped[str | None] = mapped_column(String(20))
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    snapshot_schema_version: Mapped[str | None] = mapped_column(String(40))
    snapshot_json: Mapped[dict | None] = mapped_column(JSON)
    snapshot_hash: Mapped[str | None] = mapped_column(String(64))
    engine_version: Mapped[str] = mapped_column(String(40), nullable=False, default="ruletrace-deterministic/1.0")
    normalizer_version: Mapped[str] = mapped_column(String(40), nullable=False, default="fact-normalizer/1.0")
    evaluator_version: Mapped[str] = mapped_column(String(40), nullable=False, default="rule-evaluator/1.0")
    currency_registry_version: Mapped[str] = mapped_column(String(40), nullable=False, default="currency-scale-registry/1.0")
    worker_id: Mapped[str | None] = mapped_column(String(120))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    maximum_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reason_codes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    warnings: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    verification_state: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(String(300))


class ReasoningFact(Base):
    __tablename__ = "reasoning_facts"
    __table_args__ = (
        UniqueConstraint("workspace_id", "run_id", "fact_id"),
        ForeignKeyConstraint(["workspace_id", "run_id"], ["reasoning_runs.workspace_id", "reasoning_runs.id"]),
        Index("ix_reasoning_facts_run_field", "workspace_id", "run_id", "field"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    fact_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    field: Mapped[str] = mapped_column(String(80), nullable=False)
    raw_value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[str | None] = mapped_column(Text)
    source_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID | None] = mapped_column(Uuid)
    page_number: Mapped[int | None] = mapped_column(Integer)
    source_quote: Mapped[str | None] = mapped_column(Text)
    character_start: Mapped[int | None] = mapped_column(Integer)
    character_end: Mapped[int | None] = mapped_column(Integer)
    extraction_status: Mapped[str] = mapped_column(String(20), nullable=False)
    conflict_group_id: Mapped[UUID | None] = mapped_column(Uuid)


class ReasoningRuleResult(Base):
    __tablename__ = "reasoning_rule_results"
    __table_args__ = (
        UniqueConstraint("workspace_id", "run_id", "rule_id"),
        ForeignKeyConstraint(["workspace_id", "run_id"], ["reasoning_runs.workspace_id", "reasoning_runs.id"]),
        Index("ix_reasoning_rule_results_run", "workspace_id", "run_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    rule_id: Mapped[str] = mapped_column(String(80), nullable=False)
    policy_version_id: Mapped[str] = mapped_column(String(80), nullable=False)
    rule_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    fact_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    clause_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reason_codes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    calculation_snapshot: Mapped[dict | None] = mapped_column(JSON)


class ReasoningVerification(Base):
    __tablename__ = "reasoning_verifications"
    __table_args__ = (
        UniqueConstraint("workspace_id", "run_id", "attempt_id"),
        ForeignKeyConstraint(["workspace_id", "run_id"], ["reasoning_runs.workspace_id", "reasoning_runs.id"]),
        Index("ix_reasoning_verifications_run", "workspace_id", "run_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    attempt_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    verifier_version: Mapped[str] = mapped_column(String(40), nullable=False)
    input_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    check_results: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReviewerAction(Base):
    __tablename__ = "reviewer_actions"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "run_id"], ["reasoning_runs.workspace_id", "reasoning_runs.id"]),
        CheckConstraint("action in ('accept', 'reject', 'request_information')", name="valid_action"),
        Index("ix_reviewer_actions_run", "workspace_id", "run_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    actor_subject_id: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
