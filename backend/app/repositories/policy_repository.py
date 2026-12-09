from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Policy, PolicyRule, PolicyVersion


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
    def rules(session: Session, workspace_id: UUID, version_id: UUID) -> list[PolicyRule]:
        return list(
            session.scalars(
                select(PolicyRule)
                .where(
                    PolicyRule.workspace_id == workspace_id,
                    PolicyRule.policy_version_id == version_id,
                )
                .order_by(PolicyRule.priority, PolicyRule.rule_code)
            )
        )