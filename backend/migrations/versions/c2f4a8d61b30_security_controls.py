"""Add shared rate-limit buckets and append-only security audit events.

Revision ID: c2f4a8d61b30
Revises: 9c8e2f1a5b40
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c2f4a8d61b30"
down_revision: str | None = "9c8e2f1a5b40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "security_rate_limit_buckets",
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("window_start", sa.Integer(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("key_hash"),
        sa.CheckConstraint("window_start >= 0", name="ck_security_rate_limit_buckets_valid_window"),
        sa.CheckConstraint("request_count >= 1", name="ck_security_rate_limit_buckets_positive_count"),
    )
    op.create_index(
        "ix_security_rate_limit_buckets_updated_at",
        "security_rate_limit_buckets",
        ["updated_at"],
    )
    op.create_table(
        "security_audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("actor_subject_id", sa.String(255), nullable=True),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("reason_code", sa.String(80), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("http_method", sa.String(10), nullable=False),
        sa.Column("request_path", sa.String(512), nullable=False),
        sa.Column("source_ip_hash", sa.String(64), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint(
            "event_type in ('authorization_granted', 'authorization_denied', "
            "'authentication_denied', 'rate_limit_exceeded')",
            name="ck_security_audit_events_valid_event_type",
        ),
        sa.CheckConstraint("outcome in ('granted', 'denied', 'blocked')", name="ck_security_audit_events_valid_outcome"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_security_audit_workspace_time",
        "security_audit_events",
        ["workspace_id", "created_at"],
    )
    op.create_index(
        "ix_security_audit_type_time",
        "security_audit_events",
        ["event_type", "created_at"],
    )

    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute("""
            CREATE TRIGGER trg_security_audit_events_no_update
            BEFORE UPDATE ON security_audit_events
            BEGIN SELECT RAISE(ABORT, 'security audit events are append-only'); END
        """)
        op.execute("""
            CREATE TRIGGER trg_security_audit_events_no_delete
            BEFORE DELETE ON security_audit_events
            BEGIN SELECT RAISE(ABORT, 'security audit events are append-only'); END
        """)
    elif dialect == "postgresql":
        op.execute("""
            CREATE FUNCTION guard_security_audit_events_append_only()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'security audit events are append-only'
                    USING ERRCODE = 'check_violation';
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER trg_security_audit_events_append_only
            BEFORE UPDATE OR DELETE ON security_audit_events
            FOR EACH ROW EXECUTE FUNCTION guard_security_audit_events_append_only()
        """)
    else:
        raise RuntimeError(f"Unsupported migration dialect: {dialect}")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM security_audit_events LIMIT 1")).first():
        raise RuntimeError(
            "Downgrade blocked: export/preserve security audit history before removing it."
        )
    dialect = bind.dialect.name
    if dialect == "sqlite":
        op.execute("DROP TRIGGER trg_security_audit_events_no_update")
        op.execute("DROP TRIGGER trg_security_audit_events_no_delete")
    elif dialect == "postgresql":
        op.execute(
            "DROP TRIGGER trg_security_audit_events_append_only ON security_audit_events"
        )
        op.execute("DROP FUNCTION guard_security_audit_events_append_only()")
    op.drop_index("ix_security_audit_type_time", table_name="security_audit_events")
    op.drop_index("ix_security_audit_workspace_time", table_name="security_audit_events")
    op.drop_table("security_audit_events")
    op.drop_index("ix_security_rate_limit_buckets_updated_at", table_name="security_rate_limit_buckets")
    op.drop_table("security_rate_limit_buckets")
