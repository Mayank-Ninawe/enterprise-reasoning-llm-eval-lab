import importlib.util
import json
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError

MIGRATION_DIRECTORY = Path(__file__).resolve().parents[2] / "migrations" / "versions"


def _migration(filename: str):
    path = MIGRATION_DIRECTORY / filename
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load migration {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_migration(connection, module, operation: str) -> None:
    context = MigrationContext.configure(connection)
    with Operations.context(context):
        getattr(module, operation)()


def _assert_integrity_error(connection, statement: str, values: dict) -> None:
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(text(statement), values)


def _seed_legacy_policy_rule(connection) -> tuple[str, str, str]:
    workspace_id = str(uuid4())
    policy_id = str(uuid4())
    version_id = str(uuid4())
    member_id = str(uuid4())
    rule_id = str(uuid4())
    legacy_configuration = {"limit_amount": 125, "currency": "USD"}
    connection.execute(
        text(
            "INSERT INTO workspaces (id, name, slug, status) "
            "VALUES (:id, 'Migration test', :slug, 'active')"
        ),
        {"id": workspace_id, "slug": f"migration-{workspace_id}"},
    )
    connection.execute(
        text(
            "INSERT INTO workspace_members "
            "(id, workspace_id, external_subject_id, role, status) "
            "VALUES (:id, :workspace_id, 'migration-user', 'owner', 'active')"
        ),
        {"id": member_id, "workspace_id": workspace_id},
    )
    connection.execute(
        text(
            "INSERT INTO policies "
            "(id, workspace_id, name, category, status, created_by) "
            "VALUES (:id, :workspace_id, 'Migration policy', 'Travel', 'draft', "
            "'migration-user')"
        ),
        {"id": policy_id, "workspace_id": workspace_id},
    )
    connection.execute(
        text(
            "INSERT INTO policy_versions "
            "(id, workspace_id, policy_id, version_number, effective_from, summary, "
            "status, created_by) "
            "VALUES (:id, :workspace_id, :policy_id, 1, '2026-01-01', "
            "'Migration fixture', 'draft', 'migration-user')"
        ),
        {
            "id": version_id,
            "workspace_id": workspace_id,
            "policy_id": policy_id,
        },
    )
    connection.execute(
        text(
            "INSERT INTO policy_rules "
            "(id, workspace_id, policy_version_id, rule_code, title, description, "
            "rule_type, rule_configuration, priority) "
            "VALUES (:id, :workspace_id, :version_id, 'LEGACY-01', 'Legacy rule', "
            "'Must remain unchanged', 'threshold', :configuration, 100)"
        ),
        {
            "id": rule_id,
            "workspace_id": workspace_id,
            "version_id": version_id,
            "configuration": json.dumps(legacy_configuration),
        },
    )
    return workspace_id, version_id, json.dumps(legacy_configuration)


def test_policy_rule_ast_migration_preserves_legacy_and_blocks_lossy_downgrade():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    try:
        initial = _migration("33ba9183482c_initial_schema.py")
        document_processing = _migration("c51a7d9042ef_document_processing.py")
        canonical_ast = _migration("4d7f0f3cb821_canonical_policy_rule_ast.py")
        with engine.begin() as connection:
            _run_migration(connection, initial, "upgrade")
            _run_migration(connection, document_processing, "upgrade")
            workspace_id, version_id, legacy_configuration = _seed_legacy_policy_rule(
                connection
            )
            _run_migration(connection, canonical_ast, "upgrade")

            legacy = connection.execute(
                text(
                    "SELECT rule_format, rule_type, rule_configuration "
                    "FROM policy_rules WHERE rule_code = 'LEGACY-01'"
                )
            ).one()
            assert legacy.rule_format == "legacy"
            assert legacy.rule_type == "threshold"
            assert json.loads(legacy.rule_configuration) == json.loads(
                legacy_configuration
            )

            ast_id = str(uuid4())
            canonical_configuration = json.dumps(
                {
                    "schema_version": "policy-rule-ast/1.0",
                    "rule": {
                        "kind": "category_restriction",
                        "allowed_categories": ["Travel"],
                    },
                    "applicability": None,
                }
            )
            connection.execute(
                text(
                    "INSERT INTO policy_rules "
                    "(id, workspace_id, policy_version_id, rule_code, title, "
                    "description, rule_format, rule_type, rule_configuration, priority) "
                    "VALUES (:id, :workspace_id, :version_id, 'AST-01', 'AST rule', "
                    "'Canonical fixture', 'canonical_ast', NULL, :configuration, 50)"
                ),
                {
                    "id": ast_id,
                    "workspace_id": workspace_id,
                    "version_id": version_id,
                    "configuration": canonical_configuration,
                },
            )

            _assert_integrity_error(
                connection,
                "INSERT INTO policy_rules "
                "(id, workspace_id, policy_version_id, rule_code, title, "
                "description, rule_format, rule_type, rule_configuration, priority) "
                "VALUES (:id, :workspace_id, :version_id, 'AST-01', 'Duplicate', "
                "'Duplicate code', 'canonical_ast', NULL, :configuration, 50)",
                {
                    "id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "version_id": version_id,
                    "configuration": canonical_configuration,
                },
            )

            _assert_integrity_error(
                connection,
                "INSERT INTO policy_rules "
                "(id, workspace_id, policy_version_id, rule_code, title, "
                "description, rule_format, rule_type, rule_configuration, priority) "
                "VALUES (:id, :workspace_id, :version_id, 'AST-02', 'Invalid', "
                "'Invalid schema', 'canonical_ast', NULL, :configuration, 50)",
                {
                    "id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "version_id": version_id,
                    "configuration": json.dumps(
                        {
                            "schema_version": "policy-rule-ast/2.0",
                            "rule": {"kind": "category_restriction"},
                        }
                    ),
                },
            )
            _assert_integrity_error(
                connection,
                "INSERT INTO policy_rules "
                "(id, workspace_id, policy_version_id, rule_code, title, "
                "description, rule_format, rule_type, rule_configuration, priority) "
                "VALUES (:id, :workspace_id, :version_id, 'AST-04', 'Unknown kind', "
                "'Invalid kind', 'canonical_ast', NULL, :configuration, 50)",
                {
                    "id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "version_id": version_id,
                    "configuration": json.dumps(
                        {
                            "schema_version": "policy-rule-ast/1.0",
                            "rule": {"kind": "unknown_rule"},
                        }
                    ),
                },
            )
            _assert_integrity_error(
                connection,
                "INSERT INTO policy_rules "
                "(id, workspace_id, policy_version_id, rule_code, title, "
                "description, rule_format, rule_type, rule_configuration, priority) "
                "VALUES (:id, :workspace_id, :version_id, 'AST-05', 'Fake type', "
                "'Legacy type is not canonical', 'canonical_ast', 'threshold', "
                ":configuration, 50)",
                {
                    "id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "version_id": version_id,
                    "configuration": canonical_configuration,
                },
            )
            _assert_integrity_error(
                connection,
                "INSERT INTO policy_rules "
                "(id, workspace_id, policy_version_id, rule_code, title, "
                "description, rule_format, rule_type, rule_configuration, priority) "
                "VALUES (:id, :workspace_id, :version_id, 'AST-06', 'Wrong workspace', "
                "'Ownership mismatch', 'canonical_ast', NULL, :configuration, 50)",
                {
                    "id": str(uuid4()),
                    "workspace_id": str(uuid4()),
                    "version_id": version_id,
                    "configuration": canonical_configuration,
                },
            )

            connection.execute(
                text("UPDATE policy_versions SET status = 'published' WHERE id = :id"),
                {"id": version_id},
            )
            _assert_integrity_error(
                connection,
                "UPDATE policy_rules SET title = 'mutated' WHERE id = :id",
                {"id": ast_id},
            )
            _assert_integrity_error(
                connection,
                "DELETE FROM policy_rules WHERE id = :id",
                {"id": ast_id},
            )
            _assert_integrity_error(
                connection,
                "INSERT INTO policy_rules "
                "(id, workspace_id, policy_version_id, rule_code, title, "
                "description, rule_format, rule_type, rule_configuration, priority) "
                "VALUES (:id, :workspace_id, :version_id, 'AST-03', 'Published', "
                "'Not allowed', 'canonical_ast', NULL, :configuration, 50)",
                {
                    "id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "version_id": version_id,
                    "configuration": canonical_configuration,
                },
            )
            connection.execute(
                text("UPDATE policy_versions SET status = 'draft' WHERE id = :id"),
                {"id": version_id},
            )

            with pytest.raises(RuntimeError, match="Downgrade blocked"):
                _run_migration(connection, canonical_ast, "downgrade")
            assert connection.execute(
                text("SELECT 1 FROM policy_rules WHERE id = :id"),
                {"id": ast_id},
            ).first()

            connection.execute(
                text("DELETE FROM policy_rules WHERE id = :id"),
                {"id": ast_id},
            )
            _run_migration(connection, canonical_ast, "downgrade")
            assert "rule_format" not in {
                column["name"]
                for column in inspect(connection).get_columns("policy_rules")
            }
            restored_legacy = connection.execute(
                text(
                    "SELECT rule_type, rule_configuration FROM policy_rules "
                    "WHERE rule_code = 'LEGACY-01'"
                )
            ).one()
            assert restored_legacy.rule_type == "threshold"
            assert json.loads(restored_legacy.rule_configuration) == json.loads(
                legacy_configuration
            )
    finally:
        engine.dispose()
