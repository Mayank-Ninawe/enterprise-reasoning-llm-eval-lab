from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from ..core.auth import Principal
from ..core.exceptions import AppError
from ..db.models import Case, ExpenseClaim
from ..repositories.case_repository import CaseRepository
from ..schemas.cases import CaseCreate, CaseUpdate
from .audit_service import record_case_event


def create_case(session: Session, principal: Principal, payload: CaseCreate) -> Case:
    suffix = uuid4().hex[:10].upper()
    now = datetime.now(UTC)
    case = Case(
        workspace_id=principal.workspace_id,
        case_number=f"RT-{now:%Y%m%d}-{suffix}",
        title=payload.title,
        status="draft",
        created_by=principal.subject_id,
        updated_by=principal.subject_id,
    )
    session.add(case)
    session.flush()
    session.add(
        ExpenseClaim(
            workspace_id=principal.workspace_id,
            case_id=case.id,
            requester_name=payload.requester_name,
            merchant=payload.merchant,
            category=payload.category,
            amount=payload.amount,
            currency=payload.currency,
            expense_date=payload.expense_date,
            description=payload.description,
        )
    )
    record_case_event(
        session,
        workspace_id=principal.workspace_id,
        case_id=case.id,
        actor_subject_id=principal.subject_id,
        event_type="case.created",
    )
    session.commit()
    session.refresh(case)
    return case


def get_case(session: Session, principal: Principal, case_id: UUID) -> Case:
    case = CaseRepository.get(session, principal.workspace_id, case_id)
    if case is None or (principal.role == "submitter" and case.created_by != principal.subject_id):
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    return case


def list_cases(
    session: Session,
    principal: Principal,
    *,
    page: int,
    page_size: int,
    status: str | None,
    category: str | None,
    search: str | None,
    merchant: str | None,
    created_from: date | None,
    created_to: date | None,
    sort_by: str,
    sort_direction: str,
) -> tuple[list[tuple[Case, ExpenseClaim]], int]:
    from_time = datetime.combine(created_from, time.min, tzinfo=UTC) if created_from else None
    to_time = (
        datetime.combine(created_to + timedelta(days=1), time.min, tzinfo=UTC)
        if created_to
        else None
    )
    if created_from and created_to and created_from > created_to:
        raise AppError(422, "INVALID_DATE_RANGE", "The created date range is invalid.")
    return CaseRepository.list_page(
        session,
        principal.workspace_id,
        page=page,
        page_size=page_size,
        status=status,
        category=category,
        search=search,
        merchant=merchant,
        creator=principal.subject_id if principal.role == "submitter" else None,
        created_from=from_time,
        created_to=to_time,
        sort_by=sort_by,
        sort_direction=sort_direction,
    )


def update_case(
    session: Session,
    principal: Principal,
    case_id: UUID,
    payload: CaseUpdate,
) -> Case:
    case = CaseRepository.get(session, principal.workspace_id, case_id, lock=True)
    if case is None or (principal.role == "submitter" and case.created_by != principal.subject_id):
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if case.status != "draft":
        raise AppError(409, "CASE_NOT_DRAFT", "Only draft cases can be updated.")
    if case.version != payload.version:
        raise AppError(409, "VERSION_CONFLICT", "The case changed. Reload it before editing.")
    claim = CaseRepository.get_claim(session, principal.workspace_id, case_id)
    changes = payload.model_dump(exclude={"version"}, exclude_unset=True)
    case.title = changes.pop("title", case.title)
    for field, value in changes.items():
        setattr(claim, field, value)
    case.version += 1
    case.updated_by = principal.subject_id
    record_case_event(
        session,
        workspace_id=principal.workspace_id,
        case_id=case.id,
        actor_subject_id=principal.subject_id,
        event_type="case.updated",
    )
    session.commit()
    session.refresh(case)
    return case


def submit_case(session: Session, principal: Principal, case_id: UUID) -> Case:
    case = CaseRepository.get(session, principal.workspace_id, case_id, lock=True)
    if case is None or (principal.role == "submitter" and case.created_by != principal.subject_id):
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if case.status != "draft":
        raise AppError(409, "INVALID_STATE_TRANSITION", "Only draft cases can be submitted.")
    if CaseRepository.get_claim(session, principal.workspace_id, case_id) is None:
        raise AppError(422, "CLAIM_REQUIRED", "A complete expense claim is required.")
    if CaseRepository.count_documents(session, principal.workspace_id, case_id) < 1:
        raise AppError(422, "DOCUMENT_REQUIRED", "At least one supporting document is required.")
    case.status = "submitted"
    case.version += 1
    case.updated_by = principal.subject_id
    record_case_event(
        session,
        workspace_id=principal.workspace_id,
        case_id=case.id,
        actor_subject_id=principal.subject_id,
        event_type="case.submitted",
    )
    session.commit()
    session.refresh(case)
    return case