from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ....core.auth import Principal, require_permission
from ....core.config import Settings, get_request_settings
from ....core.exceptions import AppError
from ....db.models import Policy, PolicyClause, PolicyVersion
from ....db.session import get_session
from ....repositories.policy_repository import PolicyRepository
from ....schemas.policies import (
    CanonicalPolicyRuleWriteRequest,
    PolicyCreate,
    PolicyEffectiveIntervalResponse,
    PolicyLifecycleEventResponse,
    PolicyLifecycleTransitionRequest,
    PolicyResponse,
    PolicyRuleAstValidationRequest,
    PolicyUpdate,
    PolicyVersionCreate,
    PolicyVersionResponse,
    RuleResponse,
)
from ....schemas.policy_clauses import (
    PolicyClauseCreate,
    PolicyClauseResponse,
    PolicyRuleClauseLink,
)
from ....services.policy_clause_service import (
    create_policy_clause,
    link_policy_rule_clause,
)
from ....services.policy_lifecycle_service import (
    rebuild_policy_projection,
    transition_policy_lifecycle,
    verify_policy_projection,
)
from ....services.policy_service import (
    canonical_policy_rule_response,
    create_canonical_policy_rule,
    create_policy,
    create_policy_version,
    get_policy,
    list_policies,
    update_canonical_policy_rule,
    update_policy,
    validate_policy_rule_ast,
    versions_for_policy,
)

router = APIRouter(prefix="/policies", tags=["policies"])

ReadPrincipal = Annotated[Principal, Depends(require_permission("policy:read"))]
WritePrincipal = Annotated[Principal, Depends(require_permission("policy:write"))]
DatabaseSession = Annotated[Session, Depends(get_session)]
RequestSettings = Annotated[Settings, Depends(get_request_settings)]


def version_response(session: Session, workspace_id: UUID, version: PolicyVersion) -> PolicyVersionResponse:
    rules = PolicyRepository.rules(session, workspace_id, version.id)
    ast_rules = PolicyRepository.canonical_rules(session, workspace_id, version.id)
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
        ast_rules=[canonical_policy_rule_response(rule) for rule in ast_rules],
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
    status: Literal["draft", "review", "published", "superseded", "archived"] | None = None,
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


@router.post("/{policy_id}/versions/{version_id}/lifecycle")
def transition_policy_lifecycle_endpoint(
    policy_id: UUID,
    version_id: UUID,
    payload: PolicyLifecycleTransitionRequest,
    request: Request,
    principal: WritePrincipal,
    session: DatabaseSession,
    settings: RequestSettings,
) -> dict:
    events = transition_policy_lifecycle(
        session,
        principal,
        policy_id,
        version_id,
        payload,
        request_id=getattr(request.state, "request_id", "-"),
        settings=settings,
    )
    return {
        "data": [
            PolicyLifecycleEventResponse.model_validate(event, from_attributes=True)
            for event in events
        ]
    }


@router.get("/{policy_id}/lifecycle")
def get_policy_lifecycle_endpoint(
    policy_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    from ....repositories.policy_repository import PolicyRepository

    events = PolicyRepository.lifecycle_events(session, principal.workspace_id, policy_id)
    intervals = verify_policy_projection(session, principal, policy_id)
    return {
        "data": {
            "events": [
                PolicyLifecycleEventResponse.model_validate(event, from_attributes=True)
                for event in events
            ],
            "intervals": [
                PolicyEffectiveIntervalResponse(
                    version_id=interval.version_id,
                    scope_key=interval.scope_key,
                    effective_from=interval.effective_from,
                    effective_until=interval.effective_until,
                    source_event_ids=interval.source_event_ids,
                    last_event_sequence=interval.last_event_sequence,
                    history_hash=interval.history_hash,
                )
                for interval in intervals
            ],
        }
    }


@router.post("/{policy_id}/lifecycle/rebuild")
def rebuild_policy_lifecycle_endpoint(
    policy_id: UUID,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    intervals = rebuild_policy_projection(session, principal, policy_id)
    return {
        "data": [
            PolicyEffectiveIntervalResponse(
                version_id=interval.version_id,
                scope_key=interval.scope_key,
                effective_from=interval.effective_from,
                effective_until=interval.effective_until,
                source_event_ids=interval.source_event_ids,
                last_event_sequence=interval.last_event_sequence,
                history_hash=interval.history_hash,
            )
            for interval in intervals
        ]
    }


@router.post("/{policy_id}/versions/{version_id}/rules/ast", status_code=201)
def create_canonical_policy_rule_endpoint(
    policy_id: UUID,
    version_id: UUID,
    payload: CanonicalPolicyRuleWriteRequest,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    rule = create_canonical_policy_rule(
        session,
        principal,
        policy_id,
        version_id,
        payload,
    )
    return {"data": rule}


@router.put("/{policy_id}/versions/{version_id}/rules/ast/{rule_id}")
def update_canonical_policy_rule_endpoint(
    policy_id: UUID,
    version_id: UUID,
    rule_id: UUID,
    payload: CanonicalPolicyRuleWriteRequest,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    rule = update_canonical_policy_rule(
        session,
        principal,
        policy_id,
        version_id,
        rule_id,
        payload,
    )
    return {"data": rule}


@router.post("/{policy_id}/versions/{version_id}/rules/validate-ast")
def validate_policy_rule_ast_endpoint(
    policy_id: UUID,
    version_id: UUID,
    payload: PolicyRuleAstValidationRequest,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    result = validate_policy_rule_ast(
        session,
        principal,
        policy_id,
        version_id,
        payload.rule_configuration,
    )
    return {"data": result}


def _clause_response(clause: PolicyClause) -> PolicyClauseResponse:
    return PolicyClauseResponse.model_validate(clause, from_attributes=True)


@router.get("/{policy_id}/versions/{version_id}/clauses")
def list_policy_clauses(
    policy_id: UUID,
    version_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    version = PolicyRepository.version(session, principal.workspace_id, policy_id, version_id)
    if version is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    clauses = list(
        session.scalars(
            select(PolicyClause).where(
                PolicyClause.workspace_id == principal.workspace_id,
                PolicyClause.policy_version_id == version_id,
            ).order_by(PolicyClause.clause_code)
        )
    )
    return {"data": [_clause_response(item) for item in clauses]}


@router.post("/{policy_id}/versions/{version_id}/clauses", status_code=201)
def create_policy_clause_endpoint(
    policy_id: UUID,
    version_id: UUID,
    payload: PolicyClauseCreate,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    clause = create_policy_clause(session, principal, policy_id, version_id, payload)
    return {"data": _clause_response(clause)}


@router.post("/{policy_id}/versions/{version_id}/rule-clauses")
def link_policy_rule_clause_endpoint(
    policy_id: UUID,
    version_id: UUID,
    payload: PolicyRuleClauseLink,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    link = link_policy_rule_clause(
        session,
        principal,
        policy_id,
        version_id,
        payload.rule_id,
        payload.clause_id,
        payload.link_role,
    )
    return {"data": {
        "rule_id": link.rule_id,
        "clause_id": link.clause_id,
        "link_role": link.link_role,
        "content_hash": link.content_hash,
    }}