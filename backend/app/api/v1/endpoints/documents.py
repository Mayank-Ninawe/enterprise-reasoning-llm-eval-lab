from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ....core.auth import Principal, require_permission
from ....core.exceptions import AppError
from ....db.models import PolicyVersion
from ....db.session import get_session
from ....repositories.document_processing_repository import DocumentProcessingRepository
from ....repositories.document_repository import DocumentRepository
from ....repositories.policy_repository import PolicyRepository
from ....schemas.documents import DocumentResponse
from ....services.case_service import get_case
from ....services.document_service import (
    delete_document,
    upload_case_document,
    upload_policy_document,
)

router = APIRouter(tags=["documents"])

ReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]
WritePrincipal = Annotated[Principal, Depends(require_permission("document:write"))]
PolicyWritePrincipal = Annotated[Principal, Depends(require_permission("policy:write"))]
DatabaseSession = Annotated[Session, Depends(get_session)]


def document_response(document) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        safe_display_filename=document.safe_display_filename,
        content_type_detected=document.content_type_detected,
        file_extension=document.file_extension,
        file_size_bytes=document.file_size_bytes,
        sha256_hash=document.sha256_hash,
        category=document.category,
        storage_status=document.storage_status,
        malware_scan_status=document.malware_scan_status,
        created_at=document.created_at,
        processing_status=None,
    )


@router.post("/cases/{case_id}/documents", status_code=201)
def upload_document_endpoint(
    case_id: UUID,
    request: Request,
    principal: WritePrincipal,
    session: DatabaseSession,
    file: Annotated[UploadFile, File()],
    category: Annotated[
        Literal["invoice_receipt", "expense_claim", "supporting_spreadsheet", "other"],
        Form(),
    ] = "other",
) -> dict:
    if not file.filename:
        raise AppError(400, "INVALID_UPLOAD", "A filename is required.")
    document = upload_case_document(
        session,
        principal,
        request.app.state.storage,
        request.app.state.malware_scanner,
        request.app.state.settings,
        case_id=case_id,
        filename=file.filename,
        declared_content_type=file.content_type,
        source=file.file,
        category=category,
    )
    job = DocumentProcessingRepository.get_latest_job(
        session, principal.workspace_id, document.id
    )
    response = document_response(document)
    response.processing_status = job.status if job else None
    return {"data": response}


@router.get("/cases/{case_id}/documents")
def list_case_documents_endpoint(
    case_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    get_case(session, principal, case_id)
    documents = DocumentRepository.list_for_case(session, principal.workspace_id, case_id)
    return {"data": [document_response(document) for document in documents]}


@router.post("/policies/{policy_id}/versions/{version_id}/documents", status_code=201)
def upload_policy_document_endpoint(
    policy_id: UUID,
    version_id: UUID,
    request: Request,
    principal: PolicyWritePrincipal,
    session: DatabaseSession,
    file: Annotated[UploadFile, File()],
    category: Annotated[
        Literal["invoice_receipt", "expense_claim", "supporting_spreadsheet", "other"],
        Form(),
    ] = "other",
) -> dict:
    if not file.filename:
        raise AppError(400, "INVALID_UPLOAD", "A filename is required.")
    document = upload_policy_document(
        session,
        principal,
        request.app.state.storage,
        request.app.state.malware_scanner,
        request.app.state.settings,
        policy_id=policy_id,
        version_id=version_id,
        filename=file.filename,
        declared_content_type=file.content_type,
        source=file.file,
        category=category,
    )
    job = DocumentProcessingRepository.get_latest_job(
        session, principal.workspace_id, document.id
    )
    response = document_response(document)
    response.processing_status = job.status if job else None
    return {"data": response}


@router.get("/policies/{policy_id}/versions/{version_id}/documents")
def list_policy_version_documents_endpoint(
    policy_id: UUID,
    version_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    policy = PolicyRepository.get(session, principal.workspace_id, policy_id)
    version = session.scalar(
        select(PolicyVersion).where(
            PolicyVersion.workspace_id == principal.workspace_id,
            PolicyVersion.policy_id == policy_id,
            PolicyVersion.id == version_id,
        )
    )
    if policy is None or version is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    documents = DocumentRepository.list_for_policy_version(
        session, principal.workspace_id, version_id
    )
    return {"data": [document_response(document) for document in documents]}


def scoped_document(session: Session, principal: Principal, document_id: UUID):
    document = DocumentRepository.get_for_workspace(session, principal.workspace_id, document_id)
    if document is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if document.case_id is not None:
        get_case(session, principal, document.case_id)
    elif document.policy_version_id is not None:
        version = session.scalar(
            select(PolicyVersion).where(
                PolicyVersion.workspace_id == principal.workspace_id,
                PolicyVersion.id == document.policy_version_id,
            )
        )
        if version is None or PolicyRepository.get(session, principal.workspace_id, version.policy_id) is None:
            raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    return document


@router.get("/documents/{document_id}")
def get_document_metadata_endpoint(
    document_id: UUID,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> dict:
    return {"data": document_response(scoped_document(session, principal, document_id))}


@router.get("/documents/{document_id}/download")
def download_document_endpoint(
    document_id: UUID,
    request: Request,
    principal: ReadPrincipal,
    session: DatabaseSession,
) -> FileResponse:
    document = scoped_document(session, principal, document_id)
    try:
        path = request.app.state.storage.resolve(document.storage_key)
    except ValueError as exc:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.") from exc
    if not path.is_file():
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=document.safe_display_filename,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/documents/{document_id}", status_code=204)
def delete_document_endpoint(
    document_id: UUID,
    request: Request,
    principal: WritePrincipal,
    session: DatabaseSession,
) -> None:
    delete_document(session, principal, request.app.state.storage, document_id)