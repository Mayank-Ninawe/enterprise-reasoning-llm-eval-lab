from collections.abc import Iterator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import Settings
from backend.app.db.base import Base
from backend.app.db.models import Workspace, WorkspaceMember
from backend.app.main import create_app

TEST_WORKSPACE_ID = UUID("11111111-1111-4111-8111-111111111111")
OTHER_WORKSPACE_ID = UUID("22222222-2222-4222-8222-222222222222")
TEST_SUBJECT = "local-development-admin"


@pytest.fixture
def database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        session.add_all(
            [
                Workspace(id=TEST_WORKSPACE_ID, name="Test Workspace", slug="test-workspace"),
                Workspace(id=OTHER_WORKSPACE_ID, name="Other Workspace", slug="other-workspace"),
                WorkspaceMember(
                    workspace_id=TEST_WORKSPACE_ID,
                    external_subject_id=TEST_SUBJECT,
                    role="owner",
                    status="active",
                ),
            ]
        )
        session.commit()
    yield engine, factory
    engine.dispose()


@pytest.fixture
def client(tmp_path, database) -> Iterator[TestClient]:
    engine, factory = database
    settings = Settings(
        app_env="development",
        demo_mode=True,
        firebase_auth_enabled=False,
        database_url=SecretStr("sqlite://"),
        dev_workspace_id=str(TEST_WORKSPACE_ID),
        dev_subject=TEST_SUBJECT,
        upload_dir=tmp_path / "uploads",
        allowed_hosts=["testserver"],
    )
    application = create_app(settings, engine=engine, session_factory=factory)
    with TestClient(application) as test_client:
        yield test_client