import os
import re
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import Settings, get_settings
from backend.app.db.models import (
    Case,
    CaseEvent,
    Document,
    DocumentExtraction,
    DocumentPage,
    DocumentProcessingJob,
    ExpenseClaim,
    Workspace,
    WorkspaceMember,
)
from backend.app.main import create_app

ROOT = Path(__file__).resolve().parents[3]
TEST_DATABASE_NAME_PATTERN = re.compile(r"ruletrace_test_[a-z0-9]+(?:_[a-z0-9]+)*\Z")
EXPECTED_TABLES = {
    "workspaces",
    "workspace_members",
    "cases",
    "expense_claims",
    "documents",
    "policies",
    "policy_versions",
    "policy_rules",
    "case_events",
    "security_rate_limit_buckets",
    "security_audit_events",
}


@pytest.fixture(scope="module")
def postgres_test_engine():
    test_url = os.environ.get("RULETRACE_TEST_DATABASE_URL")
    if not test_url:
        pytest.fail("Set RULETRACE_TEST_DATABASE_URL to a temporary ruletrace_test_<suffix> database.")
    parsed_url = make_url(test_url)
    if parsed_url.get_backend_name() != "postgresql":
        pytest.fail("Integration tests require a PostgreSQL database.")
    if parsed_url.host != "localhost" or parsed_url.port != 5432:
        pytest.fail("Integration tests require PostgreSQL at localhost:5432.")
    if parsed_url.database in {"ruletrace", "ruletrace_test"}:
        pytest.fail("Integration tests must not use ruletrace or the persistent ruletrace_test database.")
    if not parsed_url.database or not TEST_DATABASE_NAME_PATTERN.fullmatch(parsed_url.database):
        pytest.fail("The test database name must match ruletrace_test_<unique_suffix>.")
    application_url = make_url(get_settings().database_url.get_secret_value())
    if parsed_url.render_as_string(hide_password=True) == application_url.render_as_string(hide_password=True):
        pytest.fail("The test database URL must differ from DATABASE_URL.")

    engine = create_engine(test_url, pool_pre_ping=True)
    with engine.connect() as connection:
        database_name, server_port = connection.exec_driver_sql(
            "SELECT current_database(), inet_server_port()"
        ).one()
        if database_name != parsed_url.database or server_port != 5432:
            engine.dispose()
            pytest.fail("The connected PostgreSQL server does not match the configured test target.")

    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = test_url
    command.upgrade(config, "head")
    missing = EXPECTED_TABLES - set(inspect(engine).get_table_names())
    if missing:
        engine.dispose()
        pytest.fail(f"PostgreSQL migration did not create expected tables: {sorted(missing)}")
    yield engine
    engine.dispose()


@pytest.fixture
def postgres_client(postgres_test_engine, tmp_path) -> Iterator[tuple[TestClient, UUID]]:
    factory = sessionmaker(bind=postgres_test_engine, autoflush=False, expire_on_commit=False)
    workspace_id = uuid4()
    subject_id = f"integration-{uuid4()}"
    try:
        with factory() as session:
            session.add(
                Workspace(
                    id=workspace_id,
                    name="PostgreSQL Integration Workspace",
                    slug=f"integration-{workspace_id}",
                )
            )
            session.flush()
            session.add(
                WorkspaceMember(
                    workspace_id=workspace_id,
                    external_subject_id=subject_id,
                    role="owner",
                    status="active",
                )
            )

            session.commit()

        settings = Settings(
            app_env="development",
            demo_mode=True,
            firebase_auth_enabled=False,
            database_url=SecretStr(os.environ["RULETRACE_TEST_DATABASE_URL"]),
            dev_workspace_id=str(workspace_id),
            dev_subject=subject_id,
            upload_dir=tmp_path / "uploads",
            allowed_hosts=["testserver"],
        )
        application = create_app(settings, engine=postgres_test_engine, session_factory=factory)
        with TestClient(application) as client:
            yield client, workspace_id
    finally:
        with factory() as session:
            session.query(CaseEvent).filter_by(workspace_id=workspace_id).delete(
                synchronize_session=False
            )
            session.query(ExpenseClaim).filter_by(workspace_id=workspace_id).delete(
                synchronize_session=False
            )
            session.query(DocumentExtraction).filter_by(workspace_id=workspace_id).delete(
                synchronize_session=False
            )
            session.query(DocumentPage).filter_by(workspace_id=workspace_id).delete(
                synchronize_session=False
            )
            session.query(DocumentProcessingJob).filter_by(workspace_id=workspace_id).delete(
                synchronize_session=False
            )
            session.query(Document).filter_by(workspace_id=workspace_id).delete(
                synchronize_session=False
            )
            session.query(Case).filter_by(workspace_id=workspace_id).delete(
                synchronize_session=False
            )
            session.query(WorkspaceMember).filter_by(workspace_id=workspace_id).delete(
                synchronize_session=False
            )
            session.query(Workspace).filter_by(id=workspace_id).delete(
                synchronize_session=False
            )
            session.commit()