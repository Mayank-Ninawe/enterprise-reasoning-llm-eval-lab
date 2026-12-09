import os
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
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import Settings, get_settings
from backend.app.db.models import Workspace, WorkspaceMember
from backend.app.main import create_app

ROOT = Path(__file__).resolve().parents[3]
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
}


@pytest.fixture(scope="module")
def postgres_test_engine():
    test_url = os.environ.get("RULETRACE_TEST_DATABASE_URL")
    if not test_url:
        pytest.skip("Set RULETRACE_TEST_DATABASE_URL to the dedicated ruletrace_test PostgreSQL database.")
    parsed_url = make_url(test_url)
    if parsed_url.get_backend_name() != "postgresql" or parsed_url.database != "ruletrace_test":
        pytest.fail("Destructive/integration tests require a PostgreSQL database named exactly ruletrace_test.")
    application_url = make_url(get_settings().database_url.get_secret_value())
    if parsed_url.render_as_string(hide_password=True) == application_url.render_as_string(hide_password=True):
        pytest.fail("The test database URL must differ from DATABASE_URL.")

    engine = create_engine(test_url, pool_pre_ping=True)
    try:
        with engine.connect():
            pass
    except OperationalError:
        engine.dispose()
        pytest.skip("The dedicated ruletrace_test PostgreSQL database is not reachable.")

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
        database_url=SecretStr(os.environ["RULETRACE_TEST_DATABASE_URL"]),
        dev_workspace_id=str(workspace_id),
        dev_subject=subject_id,
        upload_dir=tmp_path / "uploads",
        allowed_hosts=["testserver"],
    )
    application = create_app(settings, engine=postgres_test_engine, session_factory=factory)
    with TestClient(application) as client:
        yield client, workspace_id