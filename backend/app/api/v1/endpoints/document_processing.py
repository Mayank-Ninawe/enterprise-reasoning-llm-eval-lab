from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request, status
from sqlalchemy.orm import Session

from ....core.auth import Principal, require_permission
from ....db.session import get_session
from ....schemas.common import DataResponse
from ....schemas.document_processing import (
    ExtractionResponse,
    ProcessingStatusResponse,
    ProcessRequest,
    ProcessResponse,
)
from ....services.document_processing_service import (
    get_document_extraction,
    get_processing_status,
    request_processing,
)
from .documents import scoped_document

router = APIRouter(tags=["document-processing"])

ReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]
WritePrincipal = Annotated[Principal, Depends(require_permission("document:write"))]
DatabaseSession = Annotated[Session, Depends(get_session)]


@router.get(
    "/documents/{document_id}/processing",
    response_model=DataResponse[ProcessingStatusResponse],
)
def get_processing_status_endpoint(
    document_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    job, page_count, ocr_engine = get_processing_status(
        session, principal, document_id
    )
    response = ProcessingStatusResponse(
        document_id=document_id,
        job_id=job.id,
        status=job.status,
        attempt_count=job.attempt_count,
        maximum_attempts=job.maximum_attempts,
        page_count=page_count,
        pipeline_version=job.pipeline_version,
        ocr_engine=ocr_engine,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        next_attempt_at=job.next_attempt_at,
        error_code=job.error_code,
        error_message=job.error_message,
    )
    return {"data": response}


@router.get(
    "/documents/{document_id}/extraction",
    response_model=DataResponse[ExtractionResponse],
)
def get_extraction_endpoint(
    document_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    extraction = get_document_extraction(session, principal, document_id)
    return {
        "data": ExtractionResponse(
            document_id=document_id,
            processing_job_id=extraction.processing_job_id,
            status=extraction.status,
            extraction=extraction.extraction_data,
            validation_results=extraction.validation_results,
            created_at=extraction.created_at,
        )
    }


@router.post(
    "/documents/{document_id}/process",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DataResponse[ProcessResponse],
)
def request_processing_endpoint(
    document_id: UUID,
    request: Request,
    principal: WritePrincipal,
    session: DatabaseSession,
    body: Annotated[ProcessRequest | None, Body()] = None,
) -> dict:
    body = body or ProcessRequest()
    scoped_document(session, principal, document_id)
    job = request_processing(
        session,
        principal,
        request.app.state.settings,
        document_id,
        retry_failed=body.retry_failed,
        reprocess=body.reprocess,
    )
    return {
        "data": ProcessResponse(
            document_id=document_id, job_id=job.id, status=job.status
        )
    }
