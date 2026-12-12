"""Add append-only policy lifecycle events and effective interval projection.

Revision ID: 71a62e9c4d10
Revises: 4d7f0f3cb821
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date

import sqlalchemy as sa
from alembic import op

revision: str = "71a62e9c4d10"
down_revision: str | None = "4d7f0f3cb821"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EVENT_TYPES = (
    "'publish', 'supersede', 'withdraw', 'restore_schedule', "
    "'submit_review', 'return_to_draft', 'archive'"
)


def _create_sqlite_guards() -> None:
    op.execute(
        """
        CREATE TRIGGER trg_policy_lifecycle_events_no_update
        BEFORE UPDATE ON policy_lifecycle_events
        BEGIN SELECT RAISE(ABORT, 'policy lifecycle events are append-only'); END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_policy_lifecycle_events_no_delete
        BEFORE DELETE ON policy_lifecycle_events
        BEGIN SELECT RAISE(ABORT, 'policy lifecycle events are append-only'); END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_policy_version_schedule_immutable
        BEFORE UPDATE ON policy_versions
        WHEN OLD.status IN ('published', 'superseded', 'archived')
         AND (
            OLD.workspace_id IS NOT NEW.workspace_id
            OR OLD.policy_id IS NOT NEW.policy_id
            OR OLD.version_number IS NOT NEW.version_number
            OR OLD.effective_from IS NOT NEW.effective_from
            OR OLD.effective_until IS NOT NEW.effective_until
            OR OLD.summary IS NOT NEW.summary
         )
        BEGIN SELECT RAISE(ABORT, 'published policy version content is immutable'); END
        """
    )


def _drop_sqlite_rule_guards() -> None:
    op.execute("DROP TRIGGER trg_policy_rules_draft_insert")
    op.execute("DROP TRIGGER trg_policy_rules_draft_update")
    op.execute("DROP TRIGGER trg_policy_rules_draft_delete")


def _create_sqlite_rule_guards() -> None:
    op.execute(
        """
        CREATE TRIGGER trg_policy_rules_draft_insert
        BEFORE INSERT ON policy_rules
        WHEN (SELECT status FROM policy_versions
              WHERE workspace_id = NEW.workspace_id
                AND id = NEW.policy_version_id) IS NOT 'draft'
        BEGIN
            SELECT RAISE(ABORT, 'policy rules may only be written to draft versions');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_policy_rules_draft_update
        BEFORE UPDATE ON policy_rules
        WHEN (SELECT status FROM policy_versions
              WHERE workspace_id = OLD.workspace_id
                AND id = OLD.policy_version_id) IS NOT 'draft'
          OR (SELECT status FROM policy_versions
              WHERE workspace_id = NEW.workspace_id
                AND id = NEW.policy_version_id) IS NOT 'draft'
        BEGIN
            SELECT RAISE(ABORT, 'published policy rules are immutable');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_policy_rules_draft_delete
        BEFORE DELETE ON policy_rules
        WHEN (SELECT status FROM policy_versions
              WHERE workspace_id = OLD.workspace_id
                AND id = OLD.policy_version_id) IS NOT 'draft'
        BEGIN
            SELECT RAISE(ABORT, 'published policy rules are immutable');
        END
        """
    )


def _replace_sqlite_rule_guards_for_version_rebuild() -> None:
    _drop_sqlite_rule_guards()
    with op.batch_alter_table("policy_versions") as batch:
        batch.drop_constraint(op.f("ck_policy_versions_valid_status"), type_="check")
        batch.create_check_constraint(
            op.f("ck_policy_versions_valid_status"),
            "status in ('draft', 'review', 'published', 'superseded', 'archived')",
        )
    _create_sqlite_rule_guards()


def _create_postgresql_guards() -> None:
    op.execute(
        """
        CREATE FUNCTION guard_policy_lifecycle_event_append_only()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'policy lifecycle events are append-only'
                USING ERRCODE = 'check_violation';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_policy_lifecycle_events_append_only
        BEFORE UPDATE OR DELETE ON policy_lifecycle_events
        FOR EACH ROW EXECUTE FUNCTION guard_policy_lifecycle_event_append_only()
        """
    )
    op.execute(
        """
        CREATE FUNCTION guard_policy_version_schedule_immutable()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.status IN ('published', 'superseded', 'archived') AND (
                OLD.workspace_id IS DISTINCT FROM NEW.workspace_id
                OR OLD.policy_id IS DISTINCT FROM NEW.policy_id
                OR OLD.version_number IS DISTINCT FROM NEW.version_number
                OR OLD.effective_from IS DISTINCT FROM NEW.effective_from
                OR OLD.effective_until IS DISTINCT FROM NEW.effective_until
                OR OLD.summary IS DISTINCT FROM NEW.summary
            ) THEN
                RAISE EXCEPTION 'published policy version content is immutable'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_policy_version_schedule_immutable
        BEFORE UPDATE ON policy_versions
        FOR EACH ROW EXECUTE FUNCTION guard_policy_version_schedule_immutable()
        """
    )


def _seed_published_versions(connection) -> None:
    from backend.app.services.policy_lifecycle_fold import (
        LifecycleEventData,
        event_hash_payload,
        fold_policy_lifecycle,
    )

    rows = connection.execute(
        sa.text(
            "SELECT workspace_id, policy_id, id, effective_from, effective_until, "
            "created_by, version_number FROM policy_versions "
            "WHERE status = 'published' "
            "ORDER BY workspace_id, policy_id, version_number, id"
        )
    ).mappings()
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["policy_id"]].append(row)

    for policy_id, versions in grouped.items():
        previous_hash = "0" * 64
        lifecycle_events = []
        for sequence, version in enumerate(versions, start=1):
            effective_from = (
                date.fromisoformat(version["effective_from"])
                if isinstance(version["effective_from"], str)
                else version["effective_from"]
            )
            effective_until = (
                date.fromisoformat(version["effective_until"])
                if isinstance(version["effective_until"], str)
                else version["effective_until"]
            )
            event_id = uuid.uuid5(
                uuid.NAMESPACE_URL, f"ruletrace:policy-publish:{version['id']}"
            )
            content_hash = event_hash_payload(
                event_id=event_id,
                policy_id=policy_id,
                version_id=version["id"],
                event_sequence=sequence,
                event_type="publish",
                event_batch_id=None,
                effective_from=effective_from,
                effective_until=effective_until,
                target_version_id=None,
                target_event_id=None,
                scope_key="global",
                scope_snapshot={},
                actor_id=version["created_by"],
                request_id="migration-71a62e9c4d10",
                reason="Imported existing published version",
                emergency=False,
                previous_hash=previous_hash,
            )
            values = {
                "id": str(event_id),
                "workspace_id": version["workspace_id"],
                "policy_id": policy_id,
                "version_id": version["id"],
                "event_sequence": sequence,
                "event_type": "publish",
                "effective_from": effective_from,
                "effective_until": effective_until,
                "scope_key": "global",
                "scope_snapshot": "{}",
                "actor_id": version["created_by"],
                "request_id": "migration-71a62e9c4d10",
                "reason": "Imported existing published version",
                "emergency": False,
                "previous_hash": previous_hash,
                "event_hash": content_hash,
            }
            connection.execute(
                sa.text(
                    "INSERT INTO policy_lifecycle_events "
                    "(id, workspace_id, policy_id, version_id, event_sequence, event_type, "
                    "effective_from, effective_until, scope_key, scope_snapshot, actor_id, "
                    "request_id, reason, emergency, previous_hash, event_hash) "
                    "VALUES (:id, :workspace_id, :policy_id, :version_id, :event_sequence, "
                    ":event_type, :effective_from, :effective_until, :scope_key, "
                    ":scope_snapshot, :actor_id, :request_id, :reason, :emergency, "
                    ":previous_hash, :event_hash)"
                ),
                values,
            )
            lifecycle_events.append(
                LifecycleEventData(
                    id=event_id,
                    policy_id=policy_id,
                    version_id=version["id"],
                    event_sequence=sequence,
                    event_type="publish",
                    event_batch_id=None,
                    effective_from=effective_from,
                    effective_until=effective_until,
                    target_version_id=None,
                    target_event_id=None,
                    scope_key="global",
                    scope_snapshot={},
                    actor_id=version["created_by"],
                    request_id="migration-71a62e9c4d10",
                    reason="Imported existing published version",
                    emergency=False,
                    previous_hash=previous_hash,
                    event_hash=content_hash,
                )
            )
            previous_hash = content_hash
        try:
            intervals, history_hash = fold_policy_lifecycle(policy_id, lifecycle_events)
        except ValueError:
            connection.execute(
                sa.text(
                    "UPDATE policies SET lifecycle_integrity_valid = :invalid "
                    "WHERE id = :policy_id"
                ),
                {"invalid": False, "policy_id": policy_id},
            )
            continue
        for interval in intervals:
            connection.execute(
                sa.text(
                    "INSERT INTO policy_effective_intervals "
                    "(id, workspace_id, policy_id, version_id, scope_key, scope_snapshot, "
                    "effective_from, effective_until, source_event_ids, last_event_sequence, "
                    "history_hash) VALUES (:id, :workspace_id, :policy_id, :version_id, "
                    ":scope_key, :scope_snapshot, :effective_from, :effective_until, "
                    ":source_event_ids, :last_event_sequence, :history_hash)"
                ),
                {
                    "id": str(
                        uuid.uuid5(
                            uuid.NAMESPACE_URL,
                            f"ruletrace:policy-interval:{policy_id}:{interval.version_id}:"
                            f"{interval.effective_from.isoformat()}",
                        )
                    ),
                    "workspace_id": versions[0]["workspace_id"],
                    "policy_id": policy_id,
                    "version_id": interval.version_id,
                    "scope_key": interval.scope_key,
                    "scope_snapshot": "{}",
                    "effective_from": interval.effective_from,
                    "effective_until": interval.effective_until,
                    "source_event_ids": json.dumps(
                        [str(value) for value in interval.source_event_ids]
                    ),
                    "last_event_sequence": interval.last_event_sequence,
                    "history_hash": history_hash,
                },
            )


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "sqlite":
        bind.exec_driver_sql("PRAGMA defer_foreign_keys=ON")
    op.add_column(
        "policies",
        sa.Column(
            "lifecycle_integrity_valid",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    if dialect == "sqlite":
        _replace_sqlite_rule_guards_for_version_rebuild()
    else:
        with op.batch_alter_table("policy_versions") as batch:
            batch.drop_constraint(op.f("ck_policy_versions_valid_status"), type_="check")
            batch.create_check_constraint(
                op.f("ck_policy_versions_valid_status"),
                "status in ('draft', 'review', 'published', 'superseded', 'archived')",
            )
    op.create_index(
        "uq_policy_versions_workspace_id_policy_id_id",
        "policy_versions",
        ["workspace_id", "policy_id", "id"],
        unique=True,
    )

    op.create_table(
        "policy_lifecycle_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("policy_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("event_sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("event_batch_id", sa.Uuid(), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("target_version_id", sa.Uuid(), nullable=True),
        sa.Column("target_event_id", sa.Uuid(), nullable=True),
        sa.Column("scope_key", sa.String(128), nullable=False),
        sa.Column("scope_snapshot", sa.JSON(), nullable=False),
        sa.Column("actor_id", sa.String(255), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("reason", sa.String(2000), nullable=True),
        sa.Column("emergency", sa.Boolean(), nullable=False),
        sa.Column("previous_hash", sa.String(64), nullable=False),
        sa.Column("event_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("event_sequence >= 1", name="ck_policy_lifecycle_events_positive_sequence"),
        sa.CheckConstraint(
            f"event_type in ({_EVENT_TYPES})",
            name="ck_policy_lifecycle_events_valid_event_type",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "policy_id"],
            ["policies.workspace_id", "policies.id"],
            name="fk_policy_lifecycle_events_policy",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "policy_id", "version_id"],
            [
                "policy_versions.workspace_id",
                "policy_versions.policy_id",
                "policy_versions.id",
            ],
            name="fk_policy_lifecycle_events_version",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "policy_id", "event_sequence",
            name="uq_policy_lifecycle_events_workspace_policy_sequence",
        ),
        sa.UniqueConstraint(
            "workspace_id", "policy_id", "id",
            name="uq_policy_lifecycle_events_workspace_policy_id",
        ),
    )
    op.create_index(
        "ix_policy_lifecycle_policy_sequence",
        "policy_lifecycle_events",
        ["workspace_id", "policy_id", "event_sequence"],
    )
    op.create_table(
        "policy_effective_intervals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("policy_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("scope_key", sa.String(128), nullable=False),
        sa.Column("scope_snapshot", sa.JSON(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("source_event_ids", sa.JSON(), nullable=False),
        sa.Column("last_event_sequence", sa.Integer(), nullable=False),
        sa.Column("history_hash", sa.String(64), nullable=False),
        sa.CheckConstraint(
            "effective_until is null or effective_until >= effective_from",
            name="ck_policy_effective_intervals_valid_effective_range",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "policy_id"],
            ["policies.workspace_id", "policies.id"],
            name="fk_policy_effective_intervals_policy",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "policy_id", "version_id"],
            [
                "policy_versions.workspace_id",
                "policy_versions.policy_id",
                "policy_versions.id",
            ],
            name="fk_policy_effective_intervals_version",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "policy_id", "version_id", "scope_key", "effective_from",
            name="uq_policy_effective_intervals_identity",
        ),
    )
    op.create_index(
        "ix_policy_effective_interval_lookup",
        "policy_effective_intervals",
        [
            "workspace_id",
            "policy_id",
            "scope_key",
            "effective_from",
            "effective_until",
        ],
    )

    if dialect == "sqlite":
        _create_sqlite_guards()
    elif dialect == "postgresql":
        _create_postgresql_guards()
    else:
        raise RuntimeError(f"Unsupported migration dialect: {dialect}")
    _seed_published_versions(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM policy_lifecycle_events LIMIT 1")).first():
        raise RuntimeError(
            "Downgrade blocked: export or preserve lifecycle history before removing it."
        )
    dialect = bind.dialect.name
    if dialect == "sqlite":
        op.execute("DROP TRIGGER trg_policy_lifecycle_events_no_update")
        op.execute("DROP TRIGGER trg_policy_lifecycle_events_no_delete")
        op.execute("DROP TRIGGER trg_policy_version_schedule_immutable")
    elif dialect == "postgresql":
        op.execute("DROP TRIGGER trg_policy_lifecycle_events_append_only ON policy_lifecycle_events")
        op.execute("DROP FUNCTION guard_policy_lifecycle_event_append_only()")
        op.execute("DROP TRIGGER trg_policy_version_schedule_immutable ON policy_versions")
        op.execute("DROP FUNCTION guard_policy_version_schedule_immutable()")

    op.drop_index("ix_policy_effective_interval_lookup", table_name="policy_effective_intervals")
    op.drop_table("policy_effective_intervals")
    op.drop_index("ix_policy_lifecycle_policy_sequence", table_name="policy_lifecycle_events")
    op.drop_table("policy_lifecycle_events")
    op.drop_index(
        "uq_policy_versions_workspace_id_policy_id_id",
        table_name="policy_versions",
    )
    if dialect == "sqlite":
        _drop_sqlite_rule_guards()
    with op.batch_alter_table("policy_versions") as batch:
        batch.drop_constraint(op.f("ck_policy_versions_valid_status"), type_="check")
        batch.create_check_constraint(
            op.f("ck_policy_versions_valid_status"),
            "status in ('draft', 'published', 'archived')",
        )
    if dialect == "sqlite":
        _create_sqlite_rule_guards()
    op.drop_column("policies", "lifecycle_integrity_valid")
