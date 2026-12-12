from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from ..base import Base


class Policy(Base):
    __tablename__ = "policies"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id"),
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        ForeignKeyConstraint(
            ["workspace_id", "created_by"],
            ["workspace_members.workspace_id", "workspace_members.external_subject_id"],
        ),
        ForeignKeyConstraint(
            ["workspace_id", "current_version_id"],
            ["policy_versions.workspace_id", "policy_versions.id"],
            name="fk_policies_current_version_workspace",
            use_alter=True,
        ),
        CheckConstraint("status in ('draft', 'published', 'archived')", name="valid_status"),
        Index("ix_policies_workspace_category_status", "workspace_id", "category", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    current_version_id: Mapped[UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    lifecycle_integrity_valid: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1"
    )


class PolicyVersion(Base):
    __tablename__ = "policy_versions"
    __table_args__ = (
        UniqueConstraint("policy_id", "version_number"),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint("workspace_id", "policy_id", "id"),
        ForeignKeyConstraint(
            ["workspace_id", "policy_id"], ["policies.workspace_id", "policies.id"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "created_by"],
            ["workspace_members.workspace_id", "workspace_members.external_subject_id"],
        ),
        CheckConstraint("version_number >= 1", name="positive_version_number"),
        CheckConstraint(
            "status in ('draft', 'review', 'published', 'superseded', 'archived')",
            name="valid_status",
        ),
        CheckConstraint(
            "effective_until is null or effective_until >= effective_from",
            name="valid_effective_range",
        ),
        Index("ix_policy_versions_workspace_policy", "workspace_id", "policy_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    policy_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date | None] = mapped_column(Date)
    summary: Mapped[str] = mapped_column(String(2000), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)


class PolicyRule(Base):
    __tablename__ = "policy_rules"
    __table_args__ = (
        UniqueConstraint("workspace_id", "policy_version_id", "id"),
        ForeignKeyConstraint(
            ["workspace_id", "policy_version_id"],
            ["policy_versions.workspace_id", "policy_versions.id"],
        ),
        UniqueConstraint("workspace_id", "policy_version_id", "rule_code"),
        CheckConstraint(
            "(rule_format = 'legacy' and rule_type in "
            "('threshold', 'required_evidence', 'categorical', 'informational')) "
            "or (rule_format = 'canonical_ast' and rule_type is null)",
            name="valid_rule_representation",
        ),
        CheckConstraint(
            "rule_format <> 'canonical_ast' or ("
            "json_type(rule_configuration) = 'object' and "
            "json_extract(rule_configuration, '$.schema_version') = 'policy-rule-ast/1.0' and "
            "json_type(rule_configuration, '$.rule') = 'object' and "
            "json_extract(rule_configuration, '$.rule.kind') in "
            "('eligibility', 'category_restriction', 'transaction_cap', 'period_cap', "
            "'currency_restriction', 'role_scope', 'geographic_scope', "
            "'required_evidence', 'exception', 'approval_requirement', "
            "'effective_date_restriction'))",
            name="canonical_ast_shape_sqlite",
        ).ddl_if(dialect="sqlite"),
        CheckConstraint(
            "rule_format <> 'canonical_ast' or ("
            "json_typeof(rule_configuration) = 'object' and "
            "rule_configuration ->> 'schema_version' = 'policy-rule-ast/1.0' and "
            "json_typeof(rule_configuration -> 'rule') = 'object' and "
            "rule_configuration -> 'rule' ->> 'kind' in "
            "('eligibility', 'category_restriction', 'transaction_cap', 'period_cap', "
            "'currency_restriction', 'role_scope', 'geographic_scope', "
            "'required_evidence', 'exception', 'approval_requirement', "
            "'effective_date_restriction'))",
            name="canonical_ast_shape_postgresql",
        ).ddl_if(dialect="postgresql"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    policy_version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    rule_code: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False)
    rule_format: Mapped[str] = mapped_column(
        String(24), nullable=False, default="legacy", server_default="legacy"
    )
    rule_type: Mapped[str | None] = mapped_column(String(40))
    rule_configuration: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PolicyLifecycleEvent(Base):
    __tablename__ = "policy_lifecycle_events"
    __table_args__ = (
        UniqueConstraint("workspace_id", "policy_id", "event_sequence"),
        UniqueConstraint("workspace_id", "policy_id", "id"),
        ForeignKeyConstraint(
            ["workspace_id", "policy_id"], ["policies.workspace_id", "policies.id"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "policy_id", "version_id"],
            [
                "policy_versions.workspace_id",
                "policy_versions.policy_id",
                "policy_versions.id",
            ],
        ),
        CheckConstraint("event_sequence >= 1", name="positive_sequence"),
        CheckConstraint(
            "event_type in ('publish', 'supersede', 'withdraw', 'restore_schedule', "
            "'submit_review', 'return_to_draft', 'archive')",
            name="valid_event_type",
        ),
        Index("ix_policy_lifecycle_policy_sequence", "workspace_id", "policy_id", "event_sequence"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    policy_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    event_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    event_batch_id: Mapped[UUID | None] = mapped_column(Uuid)
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_until: Mapped[date | None] = mapped_column(Date)
    target_version_id: Mapped[UUID | None] = mapped_column(Uuid)
    target_event_id: Mapped[UUID | None] = mapped_column(Uuid)
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False, default="global")
    scope_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    actor_id: Mapped[str] = mapped_column(String(255), nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(2000))
    emergency: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    previous_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PolicyEffectiveInterval(Base):
    __tablename__ = "policy_effective_intervals"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "policy_id", "version_id", "scope_key", "effective_from"
        ),
        ForeignKeyConstraint(
            ["workspace_id", "policy_id"], ["policies.workspace_id", "policies.id"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "policy_id", "version_id"],
            [
                "policy_versions.workspace_id",
                "policy_versions.policy_id",
                "policy_versions.id",
            ],
        ),
        CheckConstraint(
            "effective_until is null or effective_until >= effective_from",
            name="valid_effective_range",
        ),
        Index(
            "ix_policy_effective_interval_lookup",
            "workspace_id",
            "policy_id",
            "scope_key",
            "effective_from",
            "effective_until",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    policy_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    scope_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date | None] = mapped_column(Date)
    source_event_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    last_event_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    history_hash: Mapped[str] = mapped_column(String(64), nullable=False)