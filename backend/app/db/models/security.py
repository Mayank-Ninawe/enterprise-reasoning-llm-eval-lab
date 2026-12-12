from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from ..base import Base


class SecurityRateLimitBucket(Base):
    """One rolling fixed-window counter per hashed client/subject identity."""

    __tablename__ = "security_rate_limit_buckets"
    __table_args__ = (
        CheckConstraint("window_start >= 0", name="valid_window"),
        CheckConstraint("request_count >= 1", name="positive_count"),
        Index("ix_security_rate_limit_buckets_updated_at", "updated_at"),
    )

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_start: Mapped[int] = mapped_column(nullable=False)
    request_count: Mapped[int] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SecurityAuditEvent(Base):
    """Append-only record of security-relevant authentication/authorization decisions."""

    __tablename__ = "security_audit_events"
    __table_args__ = (
        CheckConstraint(
            "event_type in ('authorization_granted', 'authorization_denied', "
            "'authentication_denied', 'rate_limit_exceeded')",
            name="valid_event_type",
        ),
        CheckConstraint("outcome in ('granted', 'denied', 'blocked')", name="valid_outcome"),
        Index("ix_security_audit_workspace_time", "workspace_id", "created_at"),
        Index("ix_security_audit_type_time", "event_type", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    actor_subject_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    http_method: Mapped[str] = mapped_column(String(10), nullable=False)
    request_path: Mapped[str] = mapped_column(String(512), nullable=False)
    source_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_metadata: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
