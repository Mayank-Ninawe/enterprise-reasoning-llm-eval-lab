from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import Document


class DocumentRepository:
    @staticmethod
    def get_for_workspace(session: Session, workspace_id: UUID, document_id: UUID) -> Document | None:
        return session.scalar(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.id == document_id,
                Document.deleted_at.is_(None),
            )
        )

    @staticmethod
    def list_for_case(session: Session, workspace_id: UUID, case_id: UUID) -> list[Document]:
        return list(
            session.scalars(
                select(Document)
                .where(
                    Document.workspace_id == workspace_id,
                    Document.case_id == case_id,
                    Document.deleted_at.is_(None),
                )
                .order_by(Document.created_at.desc())
            )
        )

    @staticmethod
    def list_for_policy_version(
        session: Session, workspace_id: UUID, policy_version_id: UUID
    ) -> list[Document]:
        return list(
            session.scalars(
                select(Document)
                .where(
                    Document.workspace_id == workspace_id,
                    Document.policy_version_id == policy_version_id,
                    Document.deleted_at.is_(None),
                )
                .order_by(Document.created_at.desc())
            )
        )

    @staticmethod
    def totals_for_case(session: Session, workspace_id: UUID, case_id: UUID) -> tuple[int, int]:
        totals = session.execute(
            select(func.count(Document.id), func.coalesce(func.sum(Document.file_size_bytes), 0)).where(
                Document.workspace_id == workspace_id,
                Document.case_id == case_id,
                Document.deleted_at.is_(None),
            )
        ).one()
        return int(totals[0]), int(totals[1])

    @staticmethod
    def has_duplicate(
        session: Session, workspace_id: UUID, case_id: UUID, sha256_hash: str
    ) -> bool:
        return session.scalar(
            select(Document.id).where(
                Document.workspace_id == workspace_id,
                Document.case_id == case_id,
                Document.sha256_hash == sha256_hash,
                Document.deleted_at.is_(None),
            )
        ) is not None

    @staticmethod
    def totals_for_policy_version(
        session: Session, workspace_id: UUID, policy_version_id: UUID
    ) -> tuple[int, int]:
        totals = session.execute(
            select(func.count(Document.id), func.coalesce(func.sum(Document.file_size_bytes), 0)).where(
                Document.workspace_id == workspace_id,
                Document.policy_version_id == policy_version_id,
                Document.deleted_at.is_(None),
            )
        ).one()
        return int(totals[0]), int(totals[1])

    @staticmethod
    def has_policy_duplicate(
        session: Session, workspace_id: UUID, policy_version_id: UUID, sha256_hash: str
    ) -> bool:
        return session.scalar(
            select(Document.id).where(
                Document.workspace_id == workspace_id,
                Document.policy_version_id == policy_version_id,
                Document.sha256_hash == sha256_hash,
                Document.deleted_at.is_(None),
            )
        ) is not None