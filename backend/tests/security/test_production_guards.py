from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from backend.app.core.config import Settings
from backend.app.main import create_app


def test_production_settings_fail_closed_without_identity_provider():
    with pytest.raises(ValidationError, match="Production startup is disabled"):
        Settings(
            app_env="production",
            demo_mode=False,
            database_url=SecretStr("postgresql+psycopg://user:placeholder@localhost/ruletrace"),
        )


def test_development_identity_is_disabled_when_demo_mode_is_false(database, tmp_path):
    engine, session_factory = database
    settings = Settings(
        app_env="development",
        demo_mode=False,
        firebase_auth_enabled=False,
        database_url=SecretStr("sqlite://"),
        upload_dir=tmp_path / "uploads",
        allowed_hosts=["testserver"],
    )
    application = create_app(settings, engine=engine, session_factory=session_factory)
    with TestClient(application) as client:
        response = client.get("/api/v1/cases")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


def test_configured_workspace_must_have_active_membership(database, tmp_path):
    engine, session_factory = database
    settings = Settings(
        app_env="development",
        demo_mode=True,
        firebase_auth_enabled=False,
        database_url=SecretStr("sqlite://"),
        dev_workspace_id=str(uuid4()),
        dev_subject="missing-member",
        upload_dir=tmp_path / "uploads",
        allowed_hosts=["testserver"],
    )
    application = create_app(settings, engine=engine, session_factory=session_factory)
    with TestClient(application) as client:
        response = client.get("/api/v1/cases")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEVELOPMENT_WORKSPACE_NOT_INITIALIZED"