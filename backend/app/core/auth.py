from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from firebase_admin import auth, exceptions
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Workspace, WorkspaceMember
from ..db.session import get_session
from .config import Settings, get_request_settings
from .exceptions import AppError
from .firebase_auth import (
    FirebaseAuthConfigurationError,
    verify_firebase_id_token,
)
from .security_controls import enforce_rate_limit, record_security_event

ROLE_PERMISSIONS = {
    "owner": {
        "case:read", "case:write", "case:submit", "document:write",
        "policy:read", "policy:write", "policy:publish", "policy:lifecycle:privileged",
        "policy:review", "reasoning:request", "reasoning:review",
    },
    "admin": {
        "case:read", "case:write", "case:submit", "document:write",
        "policy:read", "policy:write", "policy:publish", "policy:lifecycle:privileged",
        "policy:review", "reasoning:request", "reasoning:review",
    },
    "reviewer": {
        "case:read", "policy:read", "policy:review",
        "reasoning:review",
    },
    "submitter": {
        "case:read", "case:write", "case:submit", "document:write",
        "policy:read", "reasoning:request",
    },
    "viewer": {"case:read", "policy:read"},
}
LOCAL_PEERS = {"127.0.0.1", "::1", "localhost", "testclient"}


@dataclass(frozen=True)
class Principal:
    subject_id: str
    workspace_id: UUID
    role: str


def _get_firebase_principal(
    authorization: str | None,
    session: Session,
    settings: Settings,
) -> Principal:
    if not authorization:
        raise AppError(401, "AUTHENTICATION_REQUIRED", "A Firebase bearer token is required.")

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise AppError(401, "AUTHENTICATION_REQUIRED", "A valid bearer token is required.")
    token = parts[1]

    if not settings.firebase_project_id or not settings.firebase_service_account_path:
        raise AppError(
            503,
            "FIREBASE_AUTH_NOT_CONFIGURED",
            "The authentication provider is not configured.",
        )

    try:
        claims = verify_firebase_id_token(
            token.strip(),
            settings.firebase_project_id,
            str(settings.firebase_service_account_path),
        )
    except (auth.InvalidIdTokenError, auth.UserDisabledError, ValueError) as exc:
        raise AppError(401, "INVALID_AUTHENTICATION_TOKEN", "The authentication token is invalid or expired.") from exc
    except FirebaseAuthConfigurationError as exc:
        raise AppError(503, "FIREBASE_AUTH_NOT_CONFIGURED", "The authentication provider is not configured.") from exc
    except exceptions.FirebaseError as exc:
        raise AppError(503, "FIREBASE_AUTH_UNAVAILABLE", "The authentication provider is temporarily unavailable.") from exc

    expected_issuer = f"https://securetoken.google.com/{settings.firebase_project_id}"
    if claims.get("aud") != settings.firebase_project_id or claims.get("iss") != expected_issuer:
        raise AppError(401, "INVALID_AUTHENTICATION_TOKEN", "The authentication token is invalid.")

    firebase_uid = claims.get("uid") or claims.get("sub")
    if not isinstance(firebase_uid, str) or not firebase_uid.strip():
        raise AppError(401, "INVALID_AUTHENTICATION_TOKEN", "The authentication token is invalid.")

    memberships = session.scalars(
        select(WorkspaceMember)
        .join(Workspace, Workspace.id == WorkspaceMember.workspace_id)
        .where(
            Workspace.status == "active",
            WorkspaceMember.external_subject_id == firebase_uid,
            WorkspaceMember.status == "active",
        )
    ).all()

    if not memberships:
        raise AppError(
            403,
            "WORKSPACE_MEMBERSHIP_REQUIRED",
            "Your account does not have an active RuleTrace workspace membership.",
        )
    if len(memberships) > 1:
        raise AppError(
            409,
            "WORKSPACE_SELECTION_REQUIRED",
            "Your account belongs to multiple workspaces. Workspace selection is required.",
        )

    membership = memberships[0]
    return Principal(firebase_uid, membership.workspace_id, membership.role)


def get_current_principal(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_request_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> Principal:
    if settings.rate_limit_enabled:
        peer = request.client.host if request.client else "unknown"
        try:
            enforce_rate_limit(
                session,
                "client-ip",
                peer,
                settings.rate_limit_ip_per_minute,
                hash_key=settings.security_hash_key.get_secret_value(),
            )
        except AppError:
            record_security_event(
                session,
                request,
                event_type="rate_limit_exceeded",
                outcome="blocked",
                reason_code="RATE_LIMIT_EXCEEDED",
                metadata={"scope": "client-ip"},
                hash_key=settings.security_hash_key.get_secret_value(),
            )
            raise

    try:
        if settings.firebase_auth_enabled:
            principal = _get_firebase_principal(authorization, session, settings)
        else:
            peer = request.client.host if request.client else ""
            if settings.app_env != "development" or not settings.demo_mode or peer not in LOCAL_PEERS:
                raise AppError(401, "AUTHENTICATION_REQUIRED", "Authentication is required.")
            try:
                workspace_id = UUID(settings.dev_workspace_id)
            except ValueError as exc:
                raise AppError(503, "DEVELOPMENT_IDENTITY_INVALID", "Development identity is not configured.") from exc
            membership = session.scalar(
                select(WorkspaceMember)
                .join(Workspace, Workspace.id == WorkspaceMember.workspace_id)
                .where(
                    Workspace.id == workspace_id,
                    Workspace.status == "active",
                    WorkspaceMember.external_subject_id == settings.dev_subject,
                    WorkspaceMember.status == "active",
                )
            )
            if membership is None:
                raise AppError(
                    503,
                    "DEVELOPMENT_WORKSPACE_NOT_INITIALIZED",
                    "The configured development workspace is not initialized.",
                )
            principal = Principal(settings.dev_subject, workspace_id, membership.role)

        if settings.rate_limit_enabled:
            try:
                enforce_rate_limit(
                    session,
                    "workspace-subject",
                    f"{principal.workspace_id}:{principal.subject_id}",
                    settings.rate_limit_subject_per_minute,
                    hash_key=settings.security_hash_key.get_secret_value(),
                )
            except AppError:
                record_security_event(
                    session,
                    request,
                    event_type="rate_limit_exceeded",
                    outcome="blocked",
                    principal=principal,
                    reason_code="RATE_LIMIT_EXCEEDED",
                    metadata={"scope": "workspace-subject"},
                    hash_key=settings.security_hash_key.get_secret_value(),
                )
                raise
        return principal
    except AppError as exc:
        if exc.code != "RATE_LIMIT_EXCEEDED":
            record_security_event(
                session,
                request,
                event_type="authentication_denied",
                outcome="denied",
                reason_code=exc.code,
                hash_key=settings.security_hash_key.get_secret_value(),
            )
        raise


def require_permission(permission: str):
    def dependency(
        request: Request,
        principal: Annotated[Principal, Depends(get_current_principal)],
        session: Annotated[Session, Depends(get_session)],
        settings: Annotated[Settings, Depends(get_request_settings)],
    ) -> Principal:
        if permission not in ROLE_PERMISSIONS.get(principal.role, set()):
            record_security_event(
                session,
                request,
                event_type="authorization_denied",
                outcome="denied",
                principal=principal,
                reason_code="FORBIDDEN",
                metadata={"permission": permission},
                hash_key=settings.security_hash_key.get_secret_value(),
            )
            raise AppError(403, "FORBIDDEN", "You are not permitted to perform this operation.")

        record_security_event(
            session,
            request,
            event_type="authorization_granted",
            outcome="granted",
            principal=principal,
            metadata={"permission": permission},
            hash_key=settings.security_hash_key.get_secret_value(),
            strict=True,
        )
        return principal

    return dependency
