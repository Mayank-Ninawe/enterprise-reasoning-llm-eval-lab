from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.auth import Principal
from ..core.exceptions import AppError
from ..db.models import Policy, PolicyRule, PolicyVersion
from ..repositories.policy_repository import PolicyRepository
from ..schemas.policies import (
    CanonicalPolicyRuleResponse,
    CanonicalPolicyRuleWriteRequest,
    PolicyCreate,
    PolicyRuleAstValidationFinding,
    PolicyRuleAstValidationResponse,
    PolicyUpdate,
    PolicyVersionCreate,
    RuleInput,
)
from ..schemas.policy_rule_ast import (
    PolicyRuleAst,
    RuleValidationResult,
    RuleValidationStatus,
    validate_rule_configuration,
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
        effective_until=payload.effective_until,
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
    if requested_status is not None:
        raise AppError(
            409,
            "LIFECYCLE_ENDPOINT_REQUIRED",
            "Use the policy lifecycle endpoint to change policy status.",
        )
    if changes and policy.status != "draft":
        raise AppError(409, "POLICY_IMMUTABLE", "Only draft policy metadata can be updated.")
    for field, value in changes.items():
        setattr(policy, field, value)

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
        effective_until=payload.effective_until,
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


def validate_policy_rule_ast(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    version_id: UUID,
    configuration: object,
) -> PolicyRuleAstValidationResponse:
    get_policy(session, principal, policy_id)
    version = PolicyRepository.version(
        session,
        principal.workspace_id,
        policy_id,
        version_id,
    )
    if version is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if version.status != "draft":
        raise AppError(
            409,
            "POLICY_VERSION_NOT_DRAFT",
            "Rule AST validation is only available for draft versions.",
        )

    result = validate_rule_configuration(configuration)
    return _validation_response(result)


def _validation_response(result: RuleValidationResult) -> PolicyRuleAstValidationResponse:
    if result.status in {
        RuleValidationStatus.UNSUPPORTED_LEGACY,
        RuleValidationStatus.UNSUPPORTED_SCHEMA,
    }:
        state = "unsupported_legacy"
    elif result.status is RuleValidationStatus.INVALID:
        state = "invalid"
    elif result.warnings:
        state = "blocked_missing_runtime_data"
    else:
        state = "valid_draft"

    findings = [
        PolicyRuleAstValidationFinding(
            code=issue.code,
            path=issue.path,
            message=issue.message,
            severity="error",
        )
        for issue in result.errors
    ]
    findings.extend(
        PolicyRuleAstValidationFinding(
            code=issue.code,
            path=issue.path,
            message=issue.message,
            severity="blocking",
        )
        for issue in result.warnings
    )
    return PolicyRuleAstValidationResponse(state=state, findings=findings)


def _require_valid_ast_for_write(configuration: object) -> PolicyRuleAst:
    result = validate_rule_configuration(configuration)
    if result.status is not RuleValidationStatus.VALID:
        if not result.errors:
            raise AppError(
                422,
                "INVALID_POLICY_RULE_AST",
                "Canonical AST validation failed without a validation finding.",
            )
        issue = result.errors[0]
        raise AppError(422, issue.code, f"{issue.path}: {issue.message}")
    if result.ast is None:
        raise AppError(
            422,
            "INVALID_POLICY_RULE_AST",
            "Canonical AST validation did not produce a parsed rule.",
        )
    return result.ast


def _locked_draft_version(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    version_id: UUID,
) -> PolicyVersion:
    policy = PolicyRepository.get(
        session,
        principal.workspace_id,
        policy_id,
        lock=True,
    )
    if policy is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if policy.status == "archived":
        raise AppError(409, "POLICY_ARCHIVED", "Archived policies cannot be changed.")
    version = PolicyRepository.version(
        session,
        principal.workspace_id,
        policy_id,
        version_id,
        lock=True,
    )
    if version is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if version.status != "draft":
        raise AppError(
            409,
            "POLICY_VERSION_NOT_DRAFT",
            "Canonical AST rules can only be changed on draft versions.",
        )
    return version


def _rule_code_conflict(error: IntegrityError) -> bool:
    diagnostic = getattr(error.orig, "diag", None)
    if (
        getattr(diagnostic, "constraint_name", None)
        == "uq_policy_rules_workspace_id_policy_version_id_rule_code"
    ):
        return True
    return (
        "UNIQUE constraint failed: "
        "policy_rules.workspace_id, policy_rules.policy_version_id, policy_rules.rule_code"
        in str(error.orig)
    )


def _commit_rule(session: Session, rule: PolicyRule) -> PolicyRule:
    session.add(rule)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if _rule_code_conflict(error):
            raise AppError(
                409,
                "DUPLICATE_RULE_CODE",
                "A rule with this code already exists in the policy version.",
            ) from error
        raise
    session.refresh(rule)
    return rule


def canonical_policy_rule_response(rule: PolicyRule) -> CanonicalPolicyRuleResponse:
    result = validate_rule_configuration(rule.rule_configuration)
    validation = _validation_response(result)
    rule_kind = result.ast.rule.kind if result.ast is not None else None
    return CanonicalPolicyRuleResponse(
        id=rule.id,
        rule_code=rule.rule_code,
        title=rule.title,
        description=rule.description,
        rule_kind=rule_kind,
        rule_configuration=rule.rule_configuration,
        priority=rule.priority,
        state=validation.state,
        findings=validation.findings,
    )


def create_canonical_policy_rule(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    version_id: UUID,
    payload: CanonicalPolicyRuleWriteRequest,
) -> CanonicalPolicyRuleResponse:
    _locked_draft_version(session, principal, policy_id, version_id)
    if PolicyRepository.rule_code_exists(
        session,
        principal.workspace_id,
        version_id,
        payload.rule_code,
    ):
        raise AppError(
            409,
            "DUPLICATE_RULE_CODE",
            "A rule with this code already exists in the policy version.",
        )
    ast = _require_valid_ast_for_write(payload.rule_configuration)
    rule = _commit_rule(
        session,
        PolicyRule(
            workspace_id=principal.workspace_id,
            policy_version_id=version_id,
            rule_code=payload.rule_code,
            title=payload.title,
            description=payload.description,
            rule_format="canonical_ast",
            rule_type=None,
            rule_configuration=ast.model_dump(mode="json", by_alias=True),
            priority=payload.priority,
        ),
    )
    return canonical_policy_rule_response(rule)


def update_canonical_policy_rule(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    version_id: UUID,
    rule_id: UUID,
    payload: CanonicalPolicyRuleWriteRequest,
) -> CanonicalPolicyRuleResponse:
    _locked_draft_version(session, principal, policy_id, version_id)
    rule = PolicyRepository.rule(
        session,
        principal.workspace_id,
        version_id,
        rule_id,
    )
    if rule is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if rule.rule_format != "canonical_ast":
        raise AppError(
            409,
            "LEGACY_RULE_NOT_CANONICAL",
            "Legacy policy rules cannot be updated through the canonical AST API.",
        )
    if PolicyRepository.rule_code_exists(
        session,
        principal.workspace_id,
        version_id,
        payload.rule_code,
        exclude_rule_id=rule_id,
    ):
        raise AppError(
            409,
            "DUPLICATE_RULE_CODE",
            "A rule with this code already exists in the policy version.",
        )
    ast = _require_valid_ast_for_write(payload.rule_configuration)
    rule.rule_code = payload.rule_code
    rule.title = payload.title
    rule.description = payload.description
    rule.rule_type = None
    rule.rule_configuration = ast.model_dump(mode="json", by_alias=True)
    rule.priority = payload.priority
    _commit_rule(session, rule)
    return canonical_policy_rule_response(rule)