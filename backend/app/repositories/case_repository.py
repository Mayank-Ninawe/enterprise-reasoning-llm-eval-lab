from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db.models import Case, CaseEvent, Document, ExpenseClaim


class CaseRepository:
    @staticmethod
    def get(session: Session, workspace_id: UUID, case_id: UUID, *, lock: bool = False) -> Case | None:
        statement = select(Case).where(
            Case.workspace_id == workspace_id,
            Case.id == case_id,
            Case.deleted_at.is_(None),
        )
        if lock:
            statement = statement.with_for_update()
        return session.scalar(statement)

    @staticmethod
    def get_claim(session: Session, workspace_id: UUID, case_id: UUID) -> ExpenseClaim | None:
        return session.scalar(
            select(ExpenseClaim).where(
                ExpenseClaim.workspace_id == workspace_id,
                ExpenseClaim.case_id == case_id,
            )
        )

    @staticmethod
    def count_documents(session: Session, workspace_id: UUID, case_id: UUID) -> int:
        return session.scalar(
            select(func.count(Document.id)).where(
                Document.workspace_id == workspace_id,
                Document.case_id == case_id,
                Document.deleted_at.is_(None),
            )
        ) or 0

    @staticmethod
    def list_documents(session: Session, workspace_id: UUID, case_id: UUID) -> list[Document]:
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
    def list_events(session: Session, workspace_id: UUID, case_id: UUID) -> list[CaseEvent]:
        return list(
            session.scalars(
                select(CaseEvent)
                .where(CaseEvent.workspace_id == workspace_id, CaseEvent.case_id == case_id)
                .order_by(CaseEvent.created_at.desc())
            )
        )

    @staticmethod
    def list_page(
        session: Session,
        workspace_id: UUID,
        *,
        page: int,
        page_size: int,
        status: str | None,
        category: str | None,
        search: str | None,
        merchant: str | None,
        creator: str | None,
        created_from,
        created_to,
        sort_by: str,
        sort_direction: str,
    ) -> tuple[list[tuple[Case, ExpenseClaim]], int]:
        statement = (
            select(Case, ExpenseClaim)
            .join(
                ExpenseClaim,
                (ExpenseClaim.workspace_id == Case.workspace_id)
                & (ExpenseClaim.case_id == Case.id),
            )
            .where(Case.workspace_id == workspace_id, Case.deleted_at.is_(None))
        )
        if status:
            statement = statement.where(Case.status == status)
        if category:
            statement = statement.where(ExpenseClaim.category == category)
        if search:
            pattern = f"%{search}%"
            statement = statement.where(
                or_(
                    Case.case_number.ilike(pattern),
                    Case.title.ilike(pattern),
                    ExpenseClaim.merchant.ilike(pattern),
                    ExpenseClaim.requester_name.ilike(pattern),
                    ExpenseClaim.category.ilike(pattern),
                )
            )
        if merchant:
            statement = statement.where(ExpenseClaim.merchant.ilike(f"%{merchant}%"))
        if creator:
            statement = statement.where(Case.created_by == creator)
        if created_from:
            statement = statement.where(Case.created_at >= created_from)
        if created_to:
            statement = statement.where(Case.created_at < created_to)

        count_statement = select(func.count()).select_from(statement.order_by(None).subquery())
        total = session.scalar(count_statement) or 0
        sort_columns = {
            "created_at": Case.created_at,
            "amount": ExpenseClaim.amount,
            "merchant": ExpenseClaim.merchant,
        }
        sort_column = sort_columns[sort_by]
        statement = statement.order_by(
            sort_column.asc() if sort_direction == "asc" else sort_column.desc(),
            Case.id,
        )
        rows = list(
            session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        )
        return rows, total