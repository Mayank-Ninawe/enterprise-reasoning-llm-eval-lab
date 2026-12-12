"""Add policy clauses and immutable reasoning run persistence.

Revision ID: 9c8e2f1a5b40
Revises: 71a62e9c4d10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9c8e2f1a5b40"
down_revision: str | None = "71a62e9c4d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("policy_rules") as batch:
            batch.create_unique_constraint(
                "uq_policy_rules_workspace_version_id",
                ["workspace_id", "policy_version_id", "id"],
            )
    else:
        op.create_unique_constraint(
            "uq_policy_rules_workspace_version_id",
            "policy_rules",
            ["workspace_id", "policy_version_id", "id"],
        )
    op.create_table(
        "policy_clauses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("clause_code", sa.String(80), nullable=False),
        sa.Column("title", sa.String(200)),
        sa.Column("source_document_id", sa.Uuid(), nullable=False),
        sa.Column("extraction_id", sa.Uuid()),
        sa.Column("processing_job_id", sa.Uuid()),
        sa.Column("document_checksum", sa.String(64), nullable=False),
        sa.Column("page_number", sa.Integer()),
        sa.Column("sheet_name", sa.String(160)),
        sa.Column("cell_reference", sa.String(40)),
        sa.Column("character_start", sa.Integer()),
        sa.Column("character_end", sa.Integer()),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("excerpt_hash", sa.String(64), nullable=False),
        sa.Column("source_snapshot_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["workspace_id", "policy_version_id"],
            ["policy_versions.workspace_id", "policy_versions.id"],
            name="fk_policy_clauses_version",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "source_document_id"],
            ["documents.workspace_id", "documents.id"],
            name="fk_policy_clauses_document",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "policy_version_id", "id", name="uq_policy_clauses_workspace_version_id"),
        sa.UniqueConstraint("workspace_id", "policy_version_id", "clause_code", name="uq_policy_clauses_workspace_version_code"),
    )
    op.create_index("ix_policy_clauses_workspace_version", "policy_clauses", ["workspace_id", "policy_version_id"])

    op.create_table(
        "policy_rule_clauses",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("clause_id", sa.Uuid(), nullable=False),
        sa.Column("link_role", sa.String(20), nullable=False),
        sa.Column("association_sequence", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.CheckConstraint("link_role in ('supporting', 'exception', 'scope')", name="ck_policy_rule_clauses_valid_link_role"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "policy_version_id", "rule_id"],
            ["policy_rules.workspace_id", "policy_rules.policy_version_id", "policy_rules.id"],
            name="fk_policy_rule_clauses_rule",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "policy_version_id", "clause_id"],
            ["policy_clauses.workspace_id", "policy_clauses.policy_version_id", "policy_clauses.id"],
            name="fk_policy_rule_clauses_clause",
        ),
        sa.PrimaryKeyConstraint("workspace_id", "policy_version_id", "rule_id", "clause_id", "link_role"),
    )
    op.create_index(
        "ix_policy_rule_clauses_lookup",
        "policy_rule_clauses",
        ["workspace_id", "policy_version_id", "clause_id", "rule_id"],
    )

    op.create_table(
        "reasoning_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("case_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("outcome", sa.String(20)),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("snapshot_schema_version", sa.String(40)),
        sa.Column("snapshot_json", sa.JSON()),
        sa.Column("snapshot_hash", sa.String(64)),
        sa.Column("engine_version", sa.String(40), nullable=False, server_default="ruletrace-deterministic/1.0"),
        sa.Column("normalizer_version", sa.String(40), nullable=False, server_default="fact-normalizer/1.0"),
        sa.Column("evaluator_version", sa.String(40), nullable=False, server_default="rule-evaluator/1.0"),
        sa.Column("currency_registry_version", sa.String(40), nullable=False, server_default="currency-scale-registry/1.0"),
        sa.Column("worker_id", sa.String(120)),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("maximum_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("reason_codes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("verification_state", sa.String(20), nullable=False, server_default="unknown"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("error_code", sa.String(80)),
        sa.Column("error_message", sa.String(300)),
        sa.CheckConstraint("status in ('queued', 'running', 'completed', 'failed')", name="ck_reasoning_runs_valid_status"),
        sa.CheckConstraint("outcome is null or outcome in ('eligible', 'ineligible', 'needs_review')", name="ck_reasoning_runs_valid_outcome"),
        sa.ForeignKeyConstraint(["workspace_id", "case_id"], ["cases.workspace_id", "cases.id"], name="fk_reasoning_runs_case"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_reasoning_runs_workspace_id"),
        sa.UniqueConstraint("workspace_id", "case_id", "idempotency_key", name="uq_reasoning_runs_idempotency"),
    )
    op.create_index("ix_reasoning_runs_workspace_case", "reasoning_runs", ["workspace_id", "case_id", "created_at"])
    op.create_index("ix_reasoning_runs_queue", "reasoning_runs", ["status", "next_attempt_at"])

    op.create_table(
        "reasoning_facts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.Column("field", sa.String(80), nullable=False),
        sa.Column("raw_value", sa.Text()),
        sa.Column("normalized_value", sa.Text()),
        sa.Column("source_kind", sa.String(20), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid()),
        sa.Column("page_number", sa.Integer()),
        sa.Column("source_quote", sa.Text()),
        sa.Column("character_start", sa.Integer()),
        sa.Column("character_end", sa.Integer()),
        sa.Column("extraction_status", sa.String(20), nullable=False),
        sa.Column("conflict_group_id", sa.Uuid()),
        sa.ForeignKeyConstraint(["workspace_id", "run_id"], ["reasoning_runs.workspace_id", "reasoning_runs.id"], name="fk_reasoning_facts_run"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "run_id", "fact_id", name="uq_reasoning_facts_run_fact"),
    )
    op.create_index("ix_reasoning_facts_run_field", "reasoning_facts", ["workspace_id", "run_id", "field"])

    op.create_table(
        "reasoning_rule_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.String(80), nullable=False),
        sa.Column("policy_version_id", sa.String(80), nullable=False),
        sa.Column("rule_snapshot", sa.JSON(), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("fact_ids", sa.JSON(), nullable=False),
        sa.Column("clause_ids", sa.JSON(), nullable=False),
        sa.Column("reason_codes", sa.JSON(), nullable=False),
        sa.Column("calculation_snapshot", sa.JSON()),
        sa.ForeignKeyConstraint(["workspace_id", "run_id"], ["reasoning_runs.workspace_id", "reasoning_runs.id"], name="fk_reasoning_rule_results_run"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "run_id", "rule_id", name="uq_reasoning_rule_results_run_rule"),
    )
    op.create_index("ix_reasoning_rule_results_run", "reasoning_rule_results", ["workspace_id", "run_id"])

    op.create_table(
        "reasoning_verifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("verifier_version", sa.String(40), nullable=False),
        sa.Column("input_snapshot_hash", sa.String(64), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("check_results", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["workspace_id", "run_id"], ["reasoning_runs.workspace_id", "reasoning_runs.id"], name="fk_reasoning_verifications_run"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "run_id", "attempt_id", name="uq_reasoning_verifications_attempt"),
    )

    op.create_table(
        "reviewer_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("actor_subject_id", sa.String(255), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("action in ('accept', 'reject', 'request_information')", name="ck_reviewer_actions_valid_action"),
        sa.ForeignKeyConstraint(["workspace_id", "run_id"], ["reasoning_runs.workspace_id", "reasoning_runs.id"], name="fk_reviewer_actions_run"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reviewer_actions_run", "reviewer_actions", ["workspace_id", "run_id", "created_at"])

    if op.get_bind().dialect.name == "sqlite":
        op.execute("""
            CREATE TRIGGER trg_reasoning_runs_terminal_immutable
            BEFORE UPDATE ON reasoning_runs
            WHEN OLD.status = 'completed' OR OLD.status = 'failed'
            BEGIN
                SELECT RAISE(ABORT, 'terminal reasoning runs are immutable');
            END
        """)
        op.execute("""
            CREATE TRIGGER trg_reviewer_actions_no_update
            BEFORE UPDATE ON reviewer_actions
            BEGIN
                SELECT RAISE(ABORT, 'reviewer actions are append-only');
            END
        """)
        op.execute("""
            CREATE TRIGGER trg_reviewer_actions_no_delete
            BEFORE DELETE ON reviewer_actions
            BEGIN
                SELECT RAISE(ABORT, 'reviewer actions are append-only');
            END
        """)
    elif op.get_bind().dialect.name == "postgresql":
        op.execute("""
            CREATE FUNCTION guard_reasoning_terminal_immutable()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF OLD.status IN ('completed', 'failed') THEN
                    RAISE EXCEPTION 'terminal reasoning runs are immutable'
                        USING ERRCODE = 'check_violation';
                END IF;
                RETURN NEW;
            END;
            $$;
        """)
        op.execute("""
            CREATE TRIGGER trg_reasoning_runs_terminal_immutable
            BEFORE UPDATE ON reasoning_runs
            FOR EACH ROW EXECUTE FUNCTION guard_reasoning_terminal_immutable();
        """)
        op.execute("""
            CREATE FUNCTION guard_reviewer_actions_append_only()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'reviewer actions are append-only'
                    USING ERRCODE = 'check_violation';
            END;
            $$;
        """)
        op.execute("""
            CREATE TRIGGER trg_reviewer_actions_append_only
            BEFORE UPDATE OR DELETE ON reviewer_actions
            FOR EACH ROW EXECUTE FUNCTION guard_reviewer_actions_append_only();
        """)
    else:
        raise RuntimeError("Unsupported migration dialect")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM reasoning_runs LIMIT 1")).first():
        raise RuntimeError("Downgrade blocked: reasoning traces cannot be safely discarded.")
    dialect = bind.dialect.name
    if dialect == "sqlite":
        op.execute("DROP TRIGGER trg_reviewer_actions_no_delete")
        op.execute("DROP TRIGGER trg_reviewer_actions_no_update")
        op.execute("DROP TRIGGER trg_reasoning_runs_terminal_immutable")
    elif dialect == "postgresql":
        op.execute("DROP TRIGGER trg_reviewer_actions_append_only ON reviewer_actions")
        op.execute("DROP FUNCTION guard_reviewer_actions_append_only()")
        op.execute("DROP TRIGGER trg_reasoning_runs_terminal_immutable ON reasoning_runs")
        op.execute("DROP FUNCTION guard_reasoning_terminal_immutable()")
    op.drop_index("ix_reviewer_actions_run", table_name="reviewer_actions")
    op.drop_table("reviewer_actions")
    op.drop_table("reasoning_verifications")
    op.drop_index("ix_reasoning_rule_results_run", table_name="reasoning_rule_results")
    op.drop_table("reasoning_rule_results")
    op.drop_index("ix_reasoning_facts_run_field", table_name="reasoning_facts")
    op.drop_table("reasoning_facts")
    op.drop_index("ix_reasoning_runs_queue", table_name="reasoning_runs")
    op.drop_index("ix_reasoning_runs_workspace_case", table_name="reasoning_runs")
    op.drop_table("reasoning_runs")
    op.drop_index("ix_policy_rule_clauses_lookup", table_name="policy_rule_clauses")
    op.drop_table("policy_rule_clauses")
    op.drop_index("ix_policy_clauses_workspace_version", table_name="policy_clauses")
    op.drop_table("policy_clauses")
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("policy_rules") as batch:
            batch.drop_constraint(
                "uq_policy_rules_workspace_version_id",
                type_="unique",
            )
    else:
        op.drop_constraint(
            "uq_policy_rules_workspace_version_id",
            "policy_rules",
            type_="unique",
        )
