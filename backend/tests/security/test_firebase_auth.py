from pathlib import Path
from uuid import uuid4

import pytest
from firebase_admin import auth as firebase_auth
from pydantic import SecretStr

from backend.app.core import firebase_auth as firebase_auth_module
from backend.app.core.auth import _get_firebase_principal
from backend.app.core.config import Settings
from backend.app.core.exceptions import AppError
from backend.app.db.models import Workspace, WorkspaceMember

PROJECT_ID = "ruletrace-security-test-project"
SERVICE_ACCOUNT_PATH = Path("unused-test-service-account.json")


def security_settings():
    return Settings(
        app_env="development",
        demo_mode=False,
        firebase_auth_enabled=True,
        firebase_project_id=PROJECT_ID,
        firebase_service_account_path=SERVICE_ACCOUNT_PATH,
        database_url=SecretStr("sqlite://"),
    )


def valid_claims(uid: str, **overrides):
    claims = {
        "uid": uid,
        "sub": uid,
        "aud": PROJECT_ID,
        "iss": f"https://securetoken.google.com/{PROJECT_ID}",
        "role": "owner",
    }
    claims.update(overrides)
    return claims


def install_fake_verifier(monkeypatch, claims):
    calls = []

    def fake_verify(token, project_id, service_account_path):
        calls.append((token, project_id, service_account_path))
        if isinstance(claims, Exception):
            raise claims
        return claims

    monkeypatch.setattr(
        "backend.app.core.auth.verify_firebase_id_token",
        fake_verify,
    )
    return calls


def assert_app_error(call, status_code: int, error_code: str):
    with pytest.raises(AppError) as captured:
        call()

    assert captured.value.status_code == status_code
    assert captured.value.code == error_code


def add_member(factory, uid: str, role="owner", status="active"):
    workspace_id = uuid4()

    with factory.begin() as session:
        session.add(
            Workspace(
                id=workspace_id,
                name="Firebase Test Workspace",
                slug=f"firebase-test-{workspace_id}",
                status="active",
            )
        )
        session.flush()

        session.add(
            WorkspaceMember(
                workspace_id=workspace_id,
                external_subject_id=uid,
                role=role,
                status=status,
            )
        )

    return workspace_id


def test_missing_bearer_token_is_rejected(database):
    _, factory = database

    with factory() as session:
        assert_app_error(
            lambda: _get_firebase_principal(None, session, security_settings()),
            401,
            "AUTHENTICATION_REQUIRED",
        )


@pytest.mark.parametrize(
    "header",
    [
        "Basic abc123",
        "Bearer",
        "Bearer ",
        "Bearer token extra",
    ],
)
def test_malformed_bearer_header_is_rejected(database, header):
    _, factory = database

    with factory() as session:
        assert_app_error(
            lambda: _get_firebase_principal(header, session, security_settings()),
            401,
            "AUTHENTICATION_REQUIRED",
        )


def test_invalid_firebase_token_is_rejected(database, monkeypatch):
    _, factory = database
    install_fake_verifier(
        monkeypatch,
        firebase_auth.InvalidIdTokenError("Invalid test token"),
    )

    with factory() as session:
        assert_app_error(
            lambda: _get_firebase_principal(
                "Bearer invalid-token",
                session,
                security_settings(),
            ),
            401,
            "INVALID_AUTHENTICATION_TOKEN",
        )


@pytest.mark.parametrize(
    "claims",
    [
        valid_claims("wrong-audience-user", aud="another-project"),
        valid_claims(
            "wrong-issuer-user",
            iss="https://securetoken.google.com/another-project",
        ),
    ],
)
def test_wrong_project_audience_or_issuer_is_rejected(
    database, monkeypatch, claims
):
    _, factory = database
    install_fake_verifier(monkeypatch, claims)

    with factory() as session:
        assert_app_error(
            lambda: _get_firebase_principal(
                "Bearer valid-looking-token",
                session,
                security_settings(),
            ),
            401,
            "INVALID_AUTHENTICATION_TOKEN",
        )


def test_missing_workspace_membership_is_rejected(database, monkeypatch):
    _, factory = database
    uid = f"unprovisioned-{uuid4()}"
    install_fake_verifier(monkeypatch, valid_claims(uid))

    with factory() as session:
        assert_app_error(
            lambda: _get_firebase_principal(
                "Bearer valid-token",
                session,
                security_settings(),
            ),
            403,
            "WORKSPACE_MEMBERSHIP_REQUIRED",
        )


def test_disabled_membership_is_rejected(database, monkeypatch):
    _, factory = database
    uid = f"disabled-{uuid4()}"
    add_member(factory, uid, status="disabled")
    install_fake_verifier(monkeypatch, valid_claims(uid))

    with factory() as session:
        assert_app_error(
            lambda: _get_firebase_principal(
                "Bearer valid-token",
                session,
                security_settings(),
            ),
            403,
            "WORKSPACE_MEMBERSHIP_REQUIRED",
        )


def test_inactive_workspace_membership_is_rejected(database, monkeypatch):
    _, factory = database
    uid = f"inactive-workspace-{uuid4()}"
    workspace_id = add_member(factory, uid)

    with factory.begin() as session:
        workspace = session.get(Workspace, workspace_id)
        workspace.status = "disabled"

    install_fake_verifier(monkeypatch, valid_claims(uid))

    with factory() as session:
        assert_app_error(
            lambda: _get_firebase_principal(
                "Bearer valid-token",
                session,
                security_settings(),
            ),
            403,
            "WORKSPACE_MEMBERSHIP_REQUIRED",
        )


def test_multiple_active_workspaces_require_selection(database, monkeypatch):
    _, factory = database
    uid = f"multi-workspace-{uuid4()}"
    add_member(factory, uid, role="owner")
    add_member(factory, uid, role="viewer")
    install_fake_verifier(monkeypatch, valid_claims(uid))

    with factory() as session:
        assert_app_error(
            lambda: _get_firebase_principal(
                "Bearer valid-token",
                session,
                security_settings(),
            ),
            409,
            "WORKSPACE_SELECTION_REQUIRED",
        )


def test_database_role_overrides_token_role_claim(database, monkeypatch):
    _, factory = database
    uid = f"role-check-{uuid4()}"
    workspace_id = add_member(factory, uid, role="viewer")

    install_fake_verifier(
        monkeypatch,
        valid_claims(uid, role="owner", admin=True),
    )

    with factory() as session:
        principal = _get_firebase_principal(
            "Bearer valid-token",
            session,
            security_settings(),
        )

    assert principal.subject_id == uid
    assert principal.workspace_id == workspace_id
    assert principal.role == "viewer"


def test_firebase_verifier_enables_revocation_check(monkeypatch):
    expected_app = object()
    captured = {}

    def fake_get_app(project_id, service_account_path):
        captured["project_id"] = project_id
        captured["service_account_path"] = service_account_path
        return expected_app

    def fake_verify(token, *, app, check_revoked):
        captured["token"] = token
        captured["app"] = app
        captured["check_revoked"] = check_revoked
        return {"uid": "verified-user"}

    monkeypatch.setattr(
        firebase_auth_module,
        "_get_firebase_app",
        fake_get_app,
    )
    monkeypatch.setattr(
        firebase_auth_module.auth,
        "verify_id_token",
        fake_verify,
    )

    result = firebase_auth_module.verify_firebase_id_token(
        "test-token",
        PROJECT_ID,
        str(SERVICE_ACCOUNT_PATH),
    )

    assert result["uid"] == "verified-user"
    assert captured["project_id"] == PROJECT_ID
    assert captured["token"] == "test-token"
    assert captured["app"] is expected_app
    assert captured["check_revoked"] is True
