import importlib.util
import json
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations" / "versions"


def load_migration(filename):
    path = MIGRATIONS / filename
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_migration(connection, module):
    context = MigrationContext.configure(connection)
    with Operations.context(context):
        module.upgrade()


def test_lifecycle_migration_backfills_published_versions_and_guards_events():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    try:
        initial = load_migration("33ba9183482c_initial_schema.py")
        document_processing = load_migration("c51a7d9042ef_document_processing.py")
        canonical_ast = load_migration("4d7f0f3cb821_canonical_policy_rule_ast.py")
        lifecycle = load_migration("71a62e9c4d10_policy_lifecycle_events.py")
        with engine.begin() as connection:
            run_migration(connection, initial)
            run_migration(connection, document_processing)
            run_migration(connection, canonical_ast)

            workspace_id, member_id, policy_id, version_id = (
                str(uuid4()) for _ in range(4)
            )
            connection.execute(
                text(
                    "INSERT INTO workspaces (id, name, slug, status) "
                    "VALUES (:id, 'Migration', :slug, 'active')"
                ),
                {"id": workspace_id, "slug": f"migration-{workspace_id}"},
            )
            connection.execute(
                text(
                    "INSERT INTO workspace_members "
                    "(id, workspace_id, external_subject_id, role, status) "
                    "VALUES (:id, :workspace_id, 'lifecycle-migration', 'owner', 'active')"
                ),
                {"id": member_id, "workspace_id": workspace_id},
            )
            connection.execute(
                text(
                    "INSERT INTO policies "
                    "(id, workspace_id, name, category, status, created_by) "
                    "VALUES (:id, :workspace_id, 'Existing', 'Travel', 'published', "
                    "'lifecycle-migration')"
                ),
                {"id": policy_id, "workspace_id": workspace_id},
            )
            connection.execute(
                text(
                    "INSERT INTO policy_versions "
                    "(id, workspace_id, policy_id, version_number, effective_from, "
                    "effective_until, summary, status, created_by) "
                    "VALUES (:id, :workspace_id, :policy_id, 1, '2026-01-01', "
                    "'2026-12-31', 'Existing published version', 'published', "
                    "'lifecycle-migration')"
                ),
                {
                    "id": version_id,
                    "workspace_id": workspace_id,
                    "policy_id": policy_id,
                },
            )

            run_migration(connection, lifecycle)
            assert connection.execute(
                text(
                    "SELECT event_sequence, event_type, effective_from "
                    "FROM policy_lifecycle_events WHERE policy_id = :policy_id"
                ),
                {"policy_id": policy_id},
            ).one() == (1, "publish", "2026-01-01")
            projected = connection.execute(
                text(
                    "SELECT version_id, effective_from, effective_until, "
                    "source_event_ids FROM policy_effective_intervals "
                    "WHERE policy_id = :policy_id"
                ),
                {"policy_id": policy_id},
            ).one()
            assert projected.version_id == version_id
            assert projected.effective_from == "2026-01-01"
            assert projected.effective_until == "2026-12-31"
            assert json.loads(projected.source_event_ids)

            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(
                    text(
                        "UPDATE policy_lifecycle_events SET reason = 'tampered' "
                        "WHERE policy_id = :policy_id"
                    ),
                    {"policy_id": policy_id},
                )
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(
                    text(
                        "DELETE FROM policy_lifecycle_events WHERE policy_id = :policy_id"
                    ),
                    {"policy_id": policy_id},
                )
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(
                    text(
                        "UPDATE policy_versions SET effective_from = '2026-02-01' "
                        "WHERE id = :version_id"
                    ),
                    {"version_id": version_id},
                )
            assert "lifecycle_integrity_valid" in {
                column["name"] for column in inspect(connection).get_columns("policies")
            }
    finally:
        engine.dispose()
