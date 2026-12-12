from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import (
    Policy,
    PolicyEffectiveInterval,
    PolicyLifecycleEvent,
    PolicyRule,
    PolicyVersion,
)


class PolicyRepository:
    @staticmethod
    def get(session: Session, workspace_id: UUID, policy_id: UUID, *, lock: bool = False) -> Policy | None:
        statement = select(Policy).where(
            Policy.workspace_id == workspace_id,
            Policy.id == policy_id,
        )
        if lock:
            statement = statement.with_for_update()
        return session.scalar(statement)

    @staticmethod
    def list_for_workspace(
        session: Session,
        workspace_id: UUID,
        *,
        search: str | None,
        category: str | None,
        status: str | None,
    ) -> list[Policy]:
        statement = select(Policy).where(Policy.workspace_id == workspace_id)
        if search:
            statement = statement.where(Policy.name.ilike(f"%{search}%"))
        if category:
            statement = statement.where(Policy.category == category)
        if status:
            statement = statement.where(Policy.status == status)
        return list(session.scalars(statement.order_by(Policy.updated_at.desc())))

    @staticmethod
    def versions(session: Session, workspace_id: UUID, policy_id: UUID) -> list[PolicyVersion]:
        return list(
            session.scalars(
                select(PolicyVersion)
                .where(
                    PolicyVersion.workspace_id == workspace_id,
                    PolicyVersion.policy_id == policy_id,
                )
                .order_by(PolicyVersion.version_number.desc())
            )
        )

    @staticmethod
    def version(
        session: Session,
        workspace_id: UUID,
        policy_id: UUID,
        version_id: UUID,
        *,
        lock: bool = False,
    ) -> PolicyVersion | None:
        statement = select(PolicyVersion).where(
            PolicyVersion.workspace_id == workspace_id,
            PolicyVersion.policy_id == policy_id,
            PolicyVersion.id == version_id,
        )
        if lock:
            statement = statement.with_for_update()
        return session.scalar(statement)

    @staticmethod
    def rules(session: Session, workspace_id: UUID, version_id: UUID) -> list[PolicyRule]:
        return list(
            session.scalars(
                select(PolicyRule)
                .where(
                    PolicyRule.workspace_id == workspace_id,
                    PolicyRule.policy_version_id == version_id,
                    PolicyRule.rule_format == "legacy",
                )
                .order_by(PolicyRule.priority, PolicyRule.rule_code)
            )
        )

    @staticmethod
    def canonical_rules(
        session: Session, workspace_id: UUID, version_id: UUID
    ) -> list[PolicyRule]:
        return list(
            session.scalars(
                select(PolicyRule)
                .where(
                    PolicyRule.workspace_id == workspace_id,
                    PolicyRule.policy_version_id == version_id,
                    PolicyRule.rule_format == "canonical_ast",
                )
                .order_by(PolicyRule.priority, PolicyRule.rule_code)
            )
        )

    @staticmethod
    def lifecycle_events(
        session: Session, workspace_id: UUID, policy_id: UUID
    ) -> list[PolicyLifecycleEvent]:
        return list(
            session.scalars(
                select(PolicyLifecycleEvent)
                .where(
                    PolicyLifecycleEvent.workspace_id == workspace_id,
                    PolicyLifecycleEvent.policy_id == policy_id,
                )
                .order_by(PolicyLifecycleEvent.event_sequence)
            )
        )

    @staticmethod
    def effective_intervals(
        session: Session, workspace_id: UUID, policy_id: UUID
    ) -> list[PolicyEffectiveInterval]:
        return list(
            session.scalars(
                select(PolicyEffectiveInterval)
                .where(
                    PolicyEffectiveInterval.workspace_id == workspace_id,
                    PolicyEffectiveInterval.policy_id == policy_id,
                )
                .order_by(
                    PolicyEffectiveInterval.effective_from,
                    PolicyEffectiveInterval.version_id,
                )
            )
        )

    @staticmethod
    def rule(
        session: Session,
        workspace_id: UUID,
        version_id: UUID,
        rule_id: UUID,
    ) -> PolicyRule | None:
        return session.scalar(
            select(PolicyRule).where(
                PolicyRule.workspace_id == workspace_id,
                PolicyRule.policy_version_id == version_id,
                PolicyRule.id == rule_id,
            )
        )

    @staticmethod
    def rule_code_exists(
        session: Session,
        workspace_id: UUID,
        version_id: UUID,
        rule_code: str,
        *,
        exclude_rule_id: UUID | None = None,
    ) -> bool:
        statement = select(PolicyRule.id).where(
            PolicyRule.workspace_id == workspace_id,
            PolicyRule.policy_version_id == version_id,
            PolicyRule.rule_code == rule_code,
        )
        if exclude_rule_id is not None:
            statement = statement.where(PolicyRule.id != exclude_rule_id)
        return session.scalar(statement) is not None