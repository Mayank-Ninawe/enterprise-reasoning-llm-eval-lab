from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ....core.auth import Principal, require_permission
from ....db.models import Case
from ....db.session import get_session
from ....repositories.case_repository import CaseRepository
from ....schemas.cases import (
    CaseCreate,
    CaseEventResponse,
    CaseListItem,
    CaseResponse,
    CaseUpdate,
    ClaimResponse,
    DocumentSummary,
)
from ....services.case_service import (
    create_case,
    get_case,
    list_cases,
    submit_case,
    update_case,
)

router = APIRouter(prefix="/cases", tags=["cases"])

ReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]
WritePrincipal = Annotated[Principal, Depends(require_permission("case:write"))]
SubmitPrincipal = Annotated[Principal, Depends(require_permission("case:submit"))]
DatabaseSession = Annotated[Session, Depends(get_session)]


def claim_response(claim) -> ClaimResponse:
    return ClaimResponse(
        requester_name=claim.requester_name,
        merchant=claim.merchant,
        category=claim.category,
        amount=claim.amount,
        currency=claim.currency,
        expense_date=claim.expense_date,
        description=claim.description,
    )


def case_response(session: Session, principal: Principal, case: Case) -> CaseResponse:
    claim = CaseRepository.get_claim(session, principal.workspace_id, case.id)
    documents = CaseRepository.list_documents(session, principal.workspace_id, case.id)
    events = CaseRepository.list_events(session, principal.workspace_id, case.id)
    return CaseResponse(
        id=case.id,
        case_number=case.case_number,
        title=case.title,
        status=case.status,
        created_at=case.created_at,
        updated_at=case.updated_at,
        version=case.version,
        claim=claim_response(claim),
        documents=[
            DocumentSummary(
                id=document.id,
                safe_display_filename=document.safe_display_filename,
                category=document.category,
                file_size_bytes=document.file_size_bytes,
                malware_scan_status=document.malware_scan_status,
                created_at=document.created_at,
            )
            for document in documents
        ],
        events=[
            CaseEventResponse(
                event_type=event.event_type,
                created_at=event.created_at,
                actor_subject_id=event.actor_subject_id,
            )
            for event in events
        ],
    )


@router.post("", status_code=201)
def create_case_endpoint(
    payload: CaseCreate,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    case = create_case(session, principal, payload)
    return {"data": case_response(session, principal, case)}


@router.get("")
def list_cases_endpoint(
    principal: ReadPrincipal,
    session: DatabaseSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    status: Literal["draft", "submitted", "awaiting_analysis"] | None = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    search: Annotated[str | None, Query(max_length=160)] = None,
    merchant: Annotated[str | None, Query(max_length=160)] = None,
    created_from: date | None = None,
    created_to: date | None = None,
    sort_by: Literal["created_at", "amount", "merchant"] = "created_at",
    sort_direction: Literal["asc", "desc"] = "desc",
) -> dict:
    rows, total = list_cases(
        session,
        principal,
        page=page,
        page_size=page_size,
        status=status,
        category=category,
        search=search,
        merchant=merchant,
        created_from=created_from,
        created_to=created_to,
        sort_by=sort_by,
        sort_direction=sort_direction,
    )
    data = [
        CaseListItem(
            id=case.id,
            case_number=case.case_number,
            title=case.title,
            status=case.status,
            created_at=case.created_at,
            updated_at=case.updated_at,
            claim=claim_response(claim),
        )
        for case, claim in rows
    ]
    return {
        "data": data,
        "meta": {"page": page, "page_size": page_size, "total": total},
    }


@router.get("/{case_id}")
def get_case_endpoint(
    case_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    case = get_case(session, principal, case_id)
    return {"data": case_response(session, principal, case)}


@router.patch("/{case_id}")
def update_case_endpoint(
    case_id: UUID,
    payload: CaseUpdate,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> dict:
    case = update_case(session, principal, case_id, payload)
    return {"data": case_response(session, principal, case)}


@router.post("/{case_id}/submit")
def submit_case_endpoint(
    case_id: UUID,
    principal: SubmitPrincipal,
    session: DatabaseSession,
) -> dict:
    case = submit_case(session, principal, case_id)
    return {"data": case_response(session, principal, case)}