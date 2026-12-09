from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.auth import Principal
from ..core.exceptions import AppError
from ..db.models import Policy, PolicyRule, PolicyVersion
from ..repositories.policy_repository import PolicyRepository
from ..schemas.policies import (
    PolicyCreate,
    PolicyUpdate,
    PolicyVersionCreate,
    RuleInput,
)


def _insert_rules(
    session: Session,
    principal: Principal,
    version_id: UUID,
    rules: list[RuleInput],
) -> None:
    for rule in rules:
        session.add(
            PolicyRule(
                workspace_id=principal.workspace_id,
                policy_version_id=version_id,
                rule_code=rule.rule_code,
                title=rule.title,
                description=rule.description,
                rule_type=rule.rule_type,
                rule_configuration=rule.rule_configuration,
                priority=rule.priority,
            )
        )


def create_policy(session: Session, principal: Principal, payload: PolicyCreate) -> Policy:
    policy = Policy(
        workspace_id=principal.workspace_id,
        name=payload.name,
        category=payload.category,
        status="draft",
        created_by=principal.subject_id,
    )
    session.add(policy)
    session.flush()
    version = PolicyVersion(
        workspace_id=principal.workspace_id,
        policy_id=policy.id,
        version_number=1,
        effective_from=payload.effective_from,
        summary=payload.summary,
        status="draft",
        created_by=principal.subject_id,
    )
    session.add(version)
    session.flush()
    policy.current_version_id = version.id
    _insert_rules(session, principal, version.id, payload.rules)
    session.commit()
    session.refresh(policy)
    return policy


def get_policy(session: Session, principal: Principal, policy_id: UUID) -> Policy:
    policy = PolicyRepository.get(session, principal.workspace_id, policy_id)
    if policy is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    return policy


def list_policies(
    session: Session,
    principal: Principal,
    *,
    search: str | None,
    category: str | None,
    status: str | None,
) -> list[Policy]:
    return PolicyRepository.list_for_workspace(
        session,
        principal.workspace_id,
        search=search,
        category=category,
        status=status,
    )


def update_policy(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    payload: PolicyUpdate,
) -> Policy:
    policy = PolicyRepository.get(session, principal.workspace_id, policy_id, lock=True)
    if policy is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    changes = payload.model_dump(exclude_unset=True)
    requested_status = changes.pop("status", None)
    if changes and policy.status != "draft":
        raise AppError(409, "POLICY_IMMUTABLE", "Only draft policy metadata can be updated.")
    for field, value in changes.items():
        setattr(policy, field, value)

    if requested_status:
        allowed = {
            "draft": {"draft", "published", "archived"},
            "published": {"published", "archived"},
            "archived": {"archived"},
        }
        if requested_status not in allowed[policy.status]:
            raise AppError(409, "INVALID_POLICY_TRANSITION", "The policy status transition is not allowed.")
        if requested_status == "published":
            version = session.scalar(
                select(PolicyVersion).where(
                    PolicyVersion.workspace_id == principal.workspace_id,
                    PolicyVersion.id == policy.current_version_id,
                )
            )
            if version is None:
                raise AppError(409, "POLICY_VERSION_REQUIRED", "A current policy version is required.")
            version.status = "published"
        policy.status = requested_status
    session.commit()
    session.refresh(policy)
    return policy


def create_policy_version(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    payload: PolicyVersionCreate,
) -> PolicyVersion:
    policy = PolicyRepository.get(session, principal.workspace_id, policy_id, lock=True)
    if policy is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if policy.status == "archived":
        raise AppError(409, "POLICY_ARCHIVED", "Archived policies cannot receive new versions.")
    current_version = session.scalar(
        select(PolicyVersion).where(
            PolicyVersion.workspace_id == principal.workspace_id,
            PolicyVersion.id == policy.current_version_id,
        )
    )
    if current_version and current_version.status == "draft":
        raise AppError(409, "DRAFT_VERSION_EXISTS", "Publish or archive the current draft version first.")
    latest_number = session.scalar(
        select(func.max(PolicyVersion.version_number)).where(
            PolicyVersion.workspace_id == principal.workspace_id,
            PolicyVersion.policy_id == policy_id,
        )
    ) or 0
    version = PolicyVersion(
        workspace_id=principal.workspace_id,
        policy_id=policy.id,
        version_number=latest_number + 1,
        effective_from=payload.effective_from,
        summary=payload.summary,
        status="draft",
        created_by=principal.subject_id,
    )
    session.add(version)
    session.flush()
    policy.current_version_id = version.id
    policy.status = "draft"
    _insert_rules(session, principal, version.id, payload.rules)
    session.commit()
    session.refresh(version)
    return version


def versions_for_policy(
    session: Session, principal: Principal, policy_id: UUID
) -> list[PolicyVersion]:
    get_policy(session, principal, policy_id)
    return PolicyRepository.versions(session, principal.workspace_id, policy_id)