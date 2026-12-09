from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import Case, Document, Policy


class OverviewRepository:
    @staticmethod
    def counts(session: Session, workspace_id: UUID) -> dict[str, int]:
        case_counts = dict(
            session.execute(
                select(Case.status, func.count(Case.id))
                .where(Case.workspace_id == workspace_id, Case.deleted_at.is_(None))
                .group_by(Case.status)
            ).all()
        )
        return {
            "total_cases": sum(case_counts.values()),
            "draft_cases": case_counts.get("draft", 0),
            "submitted_cases": case_counts.get("submitted", 0),
            "awaiting_analysis_cases": case_counts.get("awaiting_analysis", 0),
            "total_documents": session.scalar(
                select(func.count(Document.id)).where(
                    Document.workspace_id == workspace_id,
                    Document.deleted_at.is_(None),
                )
            )
            or 0,
            "total_policies": session.scalar(
                select(func.count(Policy.id)).where(Policy.workspace_id == workspace_id)
            )
            or 0,
        }