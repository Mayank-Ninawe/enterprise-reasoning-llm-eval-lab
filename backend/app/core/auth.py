from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Workspace, WorkspaceMember
from ..db.session import get_session
from .config import Settings, get_request_settings
from .exceptions import AppError

ROLE_PERMISSIONS = {
    "owner": {"case:read", "case:write", "case:submit", "document:write", "policy:read", "policy:write"},
    "admin": {"case:read", "case:write", "case:submit", "document:write", "policy:read", "policy:write"},
    "reviewer": {"case:read", "policy:read"},
    "submitter": {"case:read", "case:write", "case:submit", "document:write", "policy:read"},
    "viewer": {"case:read", "policy:read"},
}
LOCAL_PEERS = {"127.0.0.1", "::1", "localhost", "testclient"}


@dataclass(frozen=True)
class Principal:
    subject_id: str
    workspace_id: UUID
    role: str


def get_current_principal(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_request_settings)],
) -> Principal:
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
    return Principal(settings.dev_subject, workspace_id, membership.role)


def require_permission(permission: str):
    def dependency(
        principal: Annotated[Principal, Depends(get_current_principal)],
    ) -> Principal:
        if permission not in ROLE_PERMISSIONS.get(principal.role, set()):
            raise AppError(403, "FORBIDDEN", "You are not permitted to perform this operation.")
        return principal

    return dependency