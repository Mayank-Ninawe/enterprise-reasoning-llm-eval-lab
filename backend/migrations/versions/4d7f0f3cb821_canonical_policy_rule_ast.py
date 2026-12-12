"""Persist canonical policy rule ASTs alongside legacy rules.

Revision ID: 4d7f0f3cb821
Revises: c51a7d9042ef
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4d7f0f3cb821"
down_revision: str | None = "c51a7d9042ef"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LEGACY_RULE_TYPE_CHECK = (
    "rule_type in ('threshold', 'required_evidence', 'categorical', 'informational')"
)
_RULE_REPRESENTATION_CHECK = (
    "(rule_format = 'legacy' and rule_type in "
    "('threshold', 'required_evidence', 'categorical', 'informational')) "
    "or (rule_format = 'canonical_ast' and rule_type is null)"
)
_SQLITE_AST_SHAPE_CHECK = (
    "rule_format <> 'canonical_ast' or ("
    "json_type(rule_configuration) = 'object' and "
    "json_extract(rule_configuration, '$.schema_version') = 'policy-rule-ast/1.0' and "
    "json_type(rule_configuration, '$.rule') = 'object' and "
    "json_extract(rule_configuration, '$.rule.kind') in "
    "('eligibility', 'category_restriction', 'transaction_cap', 'period_cap', "
    "'currency_restriction', 'role_scope', 'geographic_scope', "
    "'required_evidence', 'exception', 'approval_requirement', "
    "'effective_date_restriction'))"
)
_POSTGRES_AST_SHAPE_CHECK = (
    "rule_format <> 'canonical_ast' or ("
    "json_typeof(rule_configuration) = 'object' and "
    "rule_configuration ->> 'schema_version' = 'policy-rule-ast/1.0' and "
    "json_typeof(rule_configuration -> 'rule') = 'object' and "
    "rule_configuration -> 'rule' ->> 'kind' in "
    "('eligibility', 'category_restriction', 'transaction_cap', 'period_cap', "
    "'currency_restriction', 'role_scope', 'geographic_scope', "
    "'required_evidence', 'exception', 'approval_requirement', "
    "'effective_date_restriction'))"
)


def _create_sqlite_immutability_triggers() -> None:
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


def _create_postgresql_immutability_trigger() -> None:
    op.execute(
        """
        CREATE FUNCTION enforce_policy_rule_draft_version()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $function$
        BEGIN
            IF TG_OP <> 'INSERT' AND EXISTS (
                SELECT 1
                FROM policy_versions
                WHERE workspace_id = OLD.workspace_id
                  AND id = OLD.policy_version_id
                  AND status IS DISTINCT FROM 'draft'
            ) THEN
                RAISE EXCEPTION 'published policy rules are immutable'
                    USING ERRCODE = 'check_violation';
            END IF;

            IF TG_OP <> 'DELETE' AND EXISTS (
                SELECT 1
                FROM policy_versions
                WHERE workspace_id = NEW.workspace_id
                  AND id = NEW.policy_version_id
                  AND status IS DISTINCT FROM 'draft'
            ) THEN
                RAISE EXCEPTION 'policy rules may only be written to draft versions'
                    USING ERRCODE = 'check_violation';
            END IF;

            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $function$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_policy_rules_draft_only
        BEFORE INSERT OR UPDATE OR DELETE ON policy_rules
        FOR EACH ROW
        EXECUTE FUNCTION enforce_policy_rule_draft_version()
        """
    )


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    op.add_column(
        "policy_rules",
        sa.Column(
            "rule_format",
            sa.String(length=24),
            server_default="legacy",
            nullable=False,
        ),
    )

    if dialect == "sqlite":
        with op.batch_alter_table("policy_rules") as batch:
            batch.drop_constraint(
                op.f("ck_policy_rules_valid_rule_type"),
                type_="check",
            )
            batch.alter_column("rule_type", existing_type=sa.String(length=40), nullable=True)
            batch.create_check_constraint(
                op.f("ck_policy_rules_valid_rule_representation"),
                _RULE_REPRESENTATION_CHECK,
            )
            batch.create_check_constraint(
                op.f("ck_policy_rules_canonical_ast_shape_sqlite"),
                _SQLITE_AST_SHAPE_CHECK,
            )
    elif dialect == "postgresql":
        op.drop_constraint(
            op.f("ck_policy_rules_valid_rule_type"),
            "policy_rules",
            type_="check",
        )
        op.alter_column(
            "policy_rules",
            "rule_type",
            existing_type=sa.String(length=40),
            nullable=True,
        )
        op.create_check_constraint(
            op.f("ck_policy_rules_valid_rule_representation"),
            "policy_rules",
            _RULE_REPRESENTATION_CHECK,
        )
        op.create_check_constraint(
            op.f("ck_policy_rules_canonical_ast_shape_postgresql"),
            "policy_rules",
            _POSTGRES_AST_SHAPE_CHECK,
        )
    else:
        raise RuntimeError(f"Unsupported migration dialect: {dialect}")

    if dialect == "sqlite":
        _create_sqlite_immutability_triggers()
    else:
        _create_postgresql_immutability_trigger()


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    canonical_rule = bind.execute(
        sa.text(
            "SELECT 1 FROM policy_rules "
            "WHERE rule_format = 'canonical_ast' LIMIT 1"
        )
    ).first()
    if canonical_rule is not None:
        raise RuntimeError(
            "Downgrade blocked: export or remove canonical AST rules before "
            "downgrading; they cannot be represented by the legacy schema."
        )

    if dialect == "sqlite":
        op.execute("DROP TRIGGER trg_policy_rules_draft_delete")
        op.execute("DROP TRIGGER trg_policy_rules_draft_update")
        op.execute("DROP TRIGGER trg_policy_rules_draft_insert")
        with op.batch_alter_table("policy_rules") as batch:
            batch.drop_constraint(
                op.f("ck_policy_rules_canonical_ast_shape_sqlite"),
                type_="check",
            )
            batch.drop_constraint(
                op.f("ck_policy_rules_valid_rule_representation"),
                type_="check",
            )
            batch.alter_column(
                "rule_type",
                existing_type=sa.String(length=40),
                nullable=False,
            )
            batch.create_check_constraint(
                op.f("ck_policy_rules_valid_rule_type"),
                _LEGACY_RULE_TYPE_CHECK,
            )
            batch.drop_column("rule_format")
    elif dialect == "postgresql":
        op.execute("DROP TRIGGER trg_policy_rules_draft_only ON policy_rules")
        op.execute("DROP FUNCTION enforce_policy_rule_draft_version()")
        op.drop_constraint(
            op.f("ck_policy_rules_canonical_ast_shape_postgresql"),
            "policy_rules",
            type_="check",
        )
        op.drop_constraint(
            op.f("ck_policy_rules_valid_rule_representation"),
            "policy_rules",
            type_="check",
        )
        op.alter_column(
            "policy_rules",
            "rule_type",
            existing_type=sa.String(length=40),
            nullable=False,
        )
        op.create_check_constraint(
            op.f("ck_policy_rules_valid_rule_type"),
            "policy_rules",
            _LEGACY_RULE_TYPE_CHECK,
        )
        op.drop_column("policy_rules", "rule_format")
    else:
        raise RuntimeError(f"Unsupported migration dialect: {dialect}")
