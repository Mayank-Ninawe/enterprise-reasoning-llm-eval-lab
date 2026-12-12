from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from ..core.auth import ROLE_PERMISSIONS, Principal
from ..core.config import Settings
from ..core.exceptions import AppError
from ..db.models import (
    Policy,
    PolicyEffectiveInterval,
    PolicyLifecycleEvent,
)
from ..repositories.policy_repository import PolicyRepository
from ..schemas.policies import PolicyLifecycleTransitionRequest
from .policy_lifecycle_fold import (
    GENESIS_HASH,
    EffectiveIntervalData,
    LifecycleEventData,
    LifecycleFoldError,
    event_hash_payload,
    fold_policy_lifecycle,
)

GLOBAL_SCOPE = "global"


def _event_data(event: PolicyLifecycleEvent) -> LifecycleEventData:
    return LifecycleEventData(
        id=event.id,
        policy_id=event.policy_id,
        version_id=event.version_id,
        event_sequence=event.event_sequence,
        event_type=event.event_type,
        event_batch_id=event.event_batch_id,
        effective_from=event.effective_from,
        effective_until=event.effective_until,
        target_version_id=event.target_version_id,
        target_event_id=event.target_event_id,
        scope_key=event.scope_key,
        scope_snapshot=event.scope_snapshot,
        actor_id=event.actor_id,
        request_id=event.request_id,
        reason=event.reason,
        emergency=event.emergency,
        previous_hash=event.previous_hash,
        event_hash=event.event_hash,
    )


def _new_event(
    *,
    workspace_id: UUID,
    policy_id: UUID,
    version_id: UUID,
    sequence: int,
    event_type: str,
    actor_id: str,
    request_id: str,
    previous_hash: str,
    event_batch_id: UUID | None = None,
    effective_from=None,
    effective_until=None,
    target_version_id: UUID | None = None,
    target_event_id: UUID | None = None,
    reason: str | None = None,
    emergency: bool = False,
) -> PolicyLifecycleEvent:
    event_id = uuid4()
    scope_snapshot = {}
    event_hash = event_hash_payload(
        event_id=event_id,
        policy_id=policy_id,
        version_id=version_id,
        event_sequence=sequence,
        event_type=event_type,
        event_batch_id=event_batch_id,
        effective_from=effective_from,
        effective_until=effective_until,
        target_version_id=target_version_id,
        target_event_id=target_event_id,
        scope_key=GLOBAL_SCOPE,
        scope_snapshot=scope_snapshot,
        actor_id=actor_id,
        request_id=request_id,
        reason=reason,
        emergency=emergency,
        previous_hash=previous_hash,
    )
    return PolicyLifecycleEvent(
        id=event_id,
        workspace_id=workspace_id,
        policy_id=policy_id,
        version_id=version_id,
        event_sequence=sequence,
        event_type=event_type,
        event_batch_id=event_batch_id,
        effective_from=effective_from,
        effective_until=effective_until,
        target_version_id=target_version_id,
        target_event_id=target_event_id,
        scope_key=GLOBAL_SCOPE,
        scope_snapshot=scope_snapshot,
        actor_id=actor_id,
        request_id=request_id[:64],
        reason=reason,
        emergency=emergency,
        previous_hash=previous_hash,
        event_hash=event_hash,
    )


def _fold(session: Session, policy_id: UUID, workspace_id: UUID):
    events = PolicyRepository.lifecycle_events(session, workspace_id, policy_id)
    return fold_policy_lifecycle(policy_id, [_event_data(event) for event in events])


def _write_projection(
    session: Session,
    policy: Policy,
    intervals: list[EffectiveIntervalData],
    history_hash: str,
) -> None:
    for existing in PolicyRepository.effective_intervals(
        session, policy.workspace_id, policy.id
    ):
        session.delete(existing)
    session.flush()
    for interval in intervals:
        session.add(
            PolicyEffectiveInterval(
                workspace_id=policy.workspace_id,
                policy_id=policy.id,
                version_id=interval.version_id,
                scope_key=interval.scope_key,
                scope_snapshot=interval.scope_snapshot,
                effective_from=interval.effective_from,
                effective_until=interval.effective_until,
                source_event_ids=[str(event_id) for event_id in interval.source_event_ids],
                last_event_sequence=interval.last_event_sequence,
                history_hash=history_hash,
            )
        )
    policy.lifecycle_integrity_valid = True
    session.flush()


def rebuild_policy_projection(
    session: Session, principal: Principal, policy_id: UUID
) -> list[PolicyEffectiveInterval]:
    policy = PolicyRepository.get(session, principal.workspace_id, policy_id, lock=True)
    if policy is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    try:
        intervals, history_hash = _fold(session, policy.id, policy.workspace_id)
    except LifecycleFoldError as error:
        policy.lifecycle_integrity_valid = False
        session.commit()
        raise AppError(
            409,
            "POLICY_LIFECYCLE_INTEGRITY_ERROR",
            "Lifecycle history cannot be folded into a valid schedule.",
        ) from error
    _write_projection(session, policy, intervals, history_hash)
    session.commit()
    return PolicyRepository.effective_intervals(session, policy.workspace_id, policy.id)


def verify_policy_projection(
    session: Session, principal: Principal, policy_id: UUID
) -> list[PolicyEffectiveInterval]:
    return verify_policy_projection_for_workspace(
        session, principal.workspace_id, policy_id
    )


def verify_policy_projection_for_workspace(
    session: Session, workspace_id: UUID, policy_id: UUID
) -> list[PolicyEffectiveInterval]:
    policy = PolicyRepository.get(session, workspace_id, policy_id)
    if policy is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if not policy.lifecycle_integrity_valid:
        raise AppError(
            409,
            "POLICY_LIFECYCLE_INTEGRITY_ERROR",
            "The policy lifecycle schedule is marked invalid.",
        )
    try:
        intervals, history_hash = _fold(session, policy.id, policy.workspace_id)
    except LifecycleFoldError as error:
        raise AppError(
            409,
            "POLICY_LIFECYCLE_INTEGRITY_ERROR",
            "Lifecycle history cannot be folded into a valid schedule.",
        ) from error
    projected = PolicyRepository.effective_intervals(
        session, workspace_id, policy_id
    )
    expected = sorted(
        (
            item.version_id,
            item.scope_key,
            item.effective_from,
            item.effective_until,
            tuple(sorted(item.scope_snapshot.items())),
            tuple(str(value) for value in item.source_event_ids),
            item.last_event_sequence,
            history_hash,
        )
        for item in intervals
    )
    actual = sorted(
        (
            item.version_id,
            item.scope_key,
            item.effective_from,
            item.effective_until,
            tuple(sorted(item.scope_snapshot.items())),
            tuple(item.source_event_ids),
            item.last_event_sequence,
            item.history_hash,
        )
        for item in projected
    )
    if actual != expected:
        raise AppError(
            409,
            "POLICY_LIFECYCLE_PROJECTION_STALE",
            "The policy lifecycle projection does not match its event history.",
        )
    return projected


def _require_permission(principal: Principal, permission: str) -> None:
    if permission not in ROLE_PERMISSIONS.get(principal.role, set()):
        raise AppError(403, "FORBIDDEN", "You are not permitted to perform this operation.")


def transition_policy_lifecycle(
    session: Session,
    principal: Principal,
    policy_id: UUID,
    version_id: UUID,
    payload: PolicyLifecycleTransitionRequest,
    *,
    request_id: str,
    settings: Settings,
) -> list[PolicyLifecycleEvent]:
    # Locking the workspace-scoped policy row serializes sequence allocation,
    # full-history validation, event append, and projection replacement.
    policy = PolicyRepository.get(
        session, principal.workspace_id, policy_id, lock=True
    )
    if policy is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    version = PolicyRepository.version(
        session, principal.workspace_id, policy_id, version_id, lock=True
    )
    if version is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")

    action = payload.action
    privileged = action in {
        "supersede", "withdraw", "restore_schedule", "emergency_withdraw"
    }
    if privileged:
        _require_permission(principal, "policy:lifecycle:privileged")
        if not settings.policy_lifecycle_privileged_enabled:
            raise AppError(
                403,
                "POLICY_LIFECYCLE_DISABLED",
                "Privileged policy lifecycle operations are not enabled.",
            )
    if action == "emergency_withdraw" and not settings.policy_emergency_operations_enabled:
        raise AppError(
            403,
            "POLICY_EMERGENCY_DISABLED",
            "Emergency policy operations are not enabled.",
        )
    if action == "publish":
        _require_permission(principal, "policy:publish")

    reason_required = action in {
        "return_to_draft", "supersede", "withdraw", "restore_schedule",
        "emergency_withdraw", "archive",
    }
    if reason_required and not payload.reason:
        raise AppError(422, "POLICY_LIFECYCLE_REASON_REQUIRED", "A reason is required.")

    transitions = {
        "submit_review": {"draft"},
        "return_to_draft": {"review"},
        "publish": {"review"},
        "supersede": {"review"},
        "withdraw": {"published", "superseded", "archived"},
        "emergency_withdraw": {"published", "superseded", "archived"},
        "restore_schedule": {"published", "superseded", "archived"},
        "archive": {"draft", "review", "published", "superseded"},
    }
    if version.status not in transitions[action]:
        raise AppError(
            409,
            "INVALID_POLICY_TRANSITION",
            f"Action '{action}' is not allowed from version state '{version.status}'.",
        )
    if action in {"publish", "supersede"} and (
        version.effective_until is not None
        and version.effective_until < version.effective_from
    ):
        raise AppError(409, "INVALID_POLICY_SCHEDULE", "The publication date range is invalid.")

    try:
        _fold(session, policy.id, policy.workspace_id)
    except LifecycleFoldError as error:
        policy.lifecycle_integrity_valid = False
        session.commit()
        raise AppError(
            409,
            "POLICY_LIFECYCLE_INTEGRITY_ERROR",
            "Lifecycle history cannot be folded into a valid schedule.",
        ) from error
    if not policy.lifecycle_integrity_valid:
        raise AppError(
            409,
            "POLICY_LIFECYCLE_INTEGRITY_ERROR",
            "The policy lifecycle schedule is marked invalid.",
        )
    existing_events = PolicyRepository.lifecycle_events(
        session, policy.workspace_id, policy.id
    )
    next_sequence = len(existing_events) + 1
    previous_hash = existing_events[-1].event_hash if existing_events else GENESIS_HASH
    events: list[PolicyLifecycleEvent] = []
    batch_id: UUID | None = None
    event_type = "withdraw" if action == "emergency_withdraw" else action

    if action == "supersede":
        if payload.predecessor_version_id is None or payload.effective_from is None:
            raise AppError(
                422,
                "INVALID_POLICY_LIFECYCLE_REQUEST",
                "Supersession requires a predecessor and effective date.",
            )
        if payload.effective_from != version.effective_from:
            raise AppError(
                409,
                "INVALID_POLICY_SCHEDULE",
                "The successor start must match its immutable initial schedule.",
            )
        predecessor = PolicyRepository.version(
            session,
            principal.workspace_id,
            policy_id,
            payload.predecessor_version_id,
            lock=True,
        )
        if predecessor is None or predecessor.status != "published":
            raise AppError(
                409,
                "INVALID_POLICY_SUPERSESSION",
                "The predecessor must be a published version in this policy.",
            )
        batch_id = uuid4()
        closing_event = _new_event(
            workspace_id=policy.workspace_id,
            policy_id=policy.id,
            version_id=predecessor.id,
            sequence=next_sequence,
            event_type="supersede",
            event_batch_id=batch_id,
            effective_from=payload.effective_from,
            target_version_id=version.id,
            target_event_id=payload.target_event_id,
            actor_id=principal.subject_id,
            request_id=request_id,
            reason=payload.reason,
            previous_hash=previous_hash,
        )
        events.append(closing_event)
        previous_hash = closing_event.event_hash
        next_sequence += 1
        event_type = "publish"

    event = _new_event(
        workspace_id=policy.workspace_id,
        policy_id=policy.id,
        version_id=version.id,
        sequence=next_sequence,
        event_type=event_type,
        event_batch_id=batch_id,
        effective_from=(
            version.effective_from
            if action in {"publish", "supersede"}
            else payload.effective_from
        ),
        effective_until=(
            version.effective_until
            if action in {"publish", "supersede"}
            else payload.effective_until
        ),
        target_version_id=(
            payload.predecessor_version_id if action == "supersede" else None
        ),
        target_event_id=payload.target_event_id,
        actor_id=principal.subject_id,
        request_id=request_id,
        reason=payload.reason,
        emergency=action == "emergency_withdraw",
        previous_hash=previous_hash,
    )
    events.append(event)

    if action in {"submit_review", "return_to_draft"}:
        version.status = "review" if action == "submit_review" else "draft"
    elif action in {"publish", "supersede"}:
        version.status = "published"
        if action == "supersede":
            predecessor.status = "superseded"
    elif action == "archive":
        version.status = "archived"

    if policy.current_version_id == version.id:
        if action == "return_to_draft":
            policy.status = "draft"
        elif action in {"publish", "supersede"}:
            policy.status = "published"
        elif action == "archive":
            policy.status = "archived"
    elif action == "supersede":
        policy.status = "published"

    session.add_all(events)
    session.flush()
    try:
        intervals, history_hash = _fold(session, policy.id, policy.workspace_id)
    except LifecycleFoldError as error:
        session.rollback()
        raise AppError(
            409,
            "INVALID_POLICY_LIFECYCLE_EVENT",
            "The requested lifecycle transition would create an invalid schedule.",
        ) from error
    _write_projection(session, policy, intervals, history_hash)
    session.commit()
    return events
