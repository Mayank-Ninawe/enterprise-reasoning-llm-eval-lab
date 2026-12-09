from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ....core.auth import Principal, require_permission
from ....db.models import Policy, PolicyVersion
from ....db.session import get_session
from ....repositories.policy_repository import PolicyRepository
from ....schemas.policies import (
    PolicyCreate,
    PolicyResponse,
    PolicyUpdate,
    PolicyVersionCreate,
    PolicyVersionResponse,
    RuleResponse,
)
from ....services.policy_service import (
    create_policy,
    create_policy_version,
    get_policy,
    list_policies,
    update_policy,
    versions_for_policy,
)

router = APIRouter(prefix="/policies", tags=["policies"])

ReadPrincipal = Annotated[Principal, Depends(require_permission("policy:read"))]
WritePrincipal = Annotated[Principal, Depends(require_permission("policy:write"))]
DatabaseSession = Annotated[Session, Depends(get_session)]


def version_response(session: Session, workspace_id: UUID, version: PolicyVersion) -> PolicyVersionResponse:
    rules = PolicyRepository.rules(session, workspace_id, version.id)
    return PolicyVersionResponse(
        id=version.id,
        version_number=version.version_number,
        effective_from=version.effective_from,
        effective_until=version.effective_until,
        summary=version.summary,
        status=version.status,
        created_at=version.created_at,
        rules=[
            RuleResponse(
                id=rule.id,
                rule_code=rule.rule_code,
                title=rule.title,
                description=rule.description,
                rule_type=rule.rule_type,
                rule_configuration=rule.rule_configuration,
                priority=rule.priority,
            )
            for rule in rules
        ],
    )


def policy_response(session: Session, workspace_id: UUID, policy: Policy) -> PolicyResponse:
    versions = PolicyRepository.versions(session, workspace_id, policy.id)
    return PolicyResponse(
        id=policy.id,
        name=policy.name,
        category=policy.category,
        status=policy.status,
        current_version_id=policy.current_version_id,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
        versions=[version_response(session, workspace_id, version) for version in versions],
    )


@router.get("")
def list_policies_endpoint(
    principal: ReadPrincipal,
    session: DatabaseSession,
    search: Annotated[str | None, Query(max_length=200)] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    status: Literal["draft", "published", "archived"] | None = None,
) -> dict:
    policies = list_policies(
        session,
        principal,
        search=search,
        category=category,
        status=status,
    )
    return {
        "data": [policy_response(session, principal.workspace_id, policy) for policy in policies]
    }


@router.post("", status_code=201)
def create_policy_endpoint(
    payload: PolicyCreate,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    policy = create_policy(session, principal, payload)
    return {"data": policy_response(session, principal.workspace_id, policy)}


@router.get("/{policy_id}")
def get_policy_endpoint(
    policy_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    policy = get_policy(session, principal, policy_id)
    return {"data": policy_response(session, principal.workspace_id, policy)}


@router.patch("/{policy_id}")
def update_policy_endpoint(
    policy_id: UUID,
    payload: PolicyUpdate,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    policy = update_policy(session, principal, policy_id, payload)
    return {"data": policy_response(session, principal.workspace_id, policy)}


@router.get("/{policy_id}/versions")
def list_policy_versions_endpoint(
    policy_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    versions = versions_for_policy(session, principal, policy_id)
    return {
        "data": [
            version_response(session, principal.workspace_id, version) for version in versions
        ]
    }


@router.post("/{policy_id}/versions", status_code=201)
def create_policy_version_endpoint(
    policy_id: UUID,
    payload: PolicyVersionCreate,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    version = create_policy_version(session, principal, policy_id, payload)
    return {"data": version_response(session, principal.workspace_id, version)}