from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.auth import Principal
from ..core.config import Settings
from ..core.exceptions import AppError
from ..db.models import Document, PolicyVersion
from ..repositories.case_repository import CaseRepository
from ..repositories.document_processing_repository import DocumentProcessingRepository
from ..repositories.document_repository import DocumentRepository
from ..repositories.policy_repository import PolicyRepository
from ..storage import (
    MalwareScanner,
    ScanStatus,
    StorageBackend,
    UploadValidationError,
    validate_staged_file,
    validate_upload_filename,
)
from ..storage.local import UploadTooLargeError
from .audit_service import record_case_event
from .document_processing.dispatcher import PIPELINE_VERSION


def _scan_staged_file(scanner: MalwareScanner, path) -> ScanStatus:
    try:
        status = scanner.scan(path)
    except Exception as exc:
        raise AppError(503, "MALWARE_SCAN_UNAVAILABLE", "The document could not be scanned.") from exc
    if status == "threat_detected":
        raise AppError(422, "MALWARE_DETECTED", "The document was rejected by the malware scanner.")
    if status == "scan_failed":
        raise AppError(503, "MALWARE_SCAN_FAILED", "The document could not be scanned.")
    if status not in {"not_scanned", "clean"}:
        raise AppError(503, "MALWARE_SCAN_FAILED", "The document could not be scanned.")
    return status


def upload_case_document(
    session: Session,
    principal: Principal,
    storage: StorageBackend,
    scanner: MalwareScanner,
    settings: Settings,
    *,
    case_id: UUID,
    filename: str,
    declared_content_type: str | None,
    source,
    category: str,
) -> Document:
    case = CaseRepository.get(session, principal.workspace_id, case_id, lock=True)
    if case is None or (principal.role == "submitter" and case.created_by != principal.subject_id):
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if case.status != "draft":
        raise AppError(409, "CASE_NOT_DRAFT", "Documents can only be added to draft cases.")
    try:
        safe_name, extension = validate_upload_filename(filename)
    except UploadValidationError as exc:
        raise AppError(400, "INVALID_UPLOAD", str(exc)) from exc

    count, current_bytes = DocumentRepository.totals_for_case(
        session, principal.workspace_id, case_id
    )
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    case_limit = settings.max_case_storage_mb * 1024 * 1024
    if count >= settings.max_files_per_case:
        raise AppError(413, "CASE_FILE_LIMIT", "The case has reached its document count limit.")

    try:
        staged = storage.stage(source, max_bytes)
    except UploadTooLargeError as exc:
        raise AppError(413, "UPLOAD_TOO_LARGE", "The document exceeds the configured size limit.") from exc
    except ValueError as exc:
        raise AppError(400, "INVALID_UPLOAD", str(exc)) from exc

    storage_key = None
    try:
        if current_bytes + staged.size_bytes > case_limit:
            raise AppError(413, "CASE_STORAGE_LIMIT", "The case has reached its storage limit.")
        try:
            detected_type = validate_staged_file(staged.path, extension, declared_content_type)
        except UploadValidationError as exc:
            raise AppError(400, "INVALID_UPLOAD", str(exc)) from exc
        malware_scan_status = _scan_staged_file(scanner, staged.path)
        if DocumentRepository.has_duplicate(
            session, principal.workspace_id, case_id, staged.sha256_hash
        ):
            raise AppError(409, "DUPLICATE_DOCUMENT", "This document is already attached to the case.")

        document_id = uuid4()
        try:
            storage_key = storage.finalize(
                staged,
                principal.workspace_id,
                "case",
                case_id,
                document_id,
            )
            document = Document(
                id=document_id,
                workspace_id=principal.workspace_id,
                case_id=case_id,
                policy_version_id=None,
                original_filename=safe_name,
                safe_display_filename=safe_name,
                storage_key=storage_key,
                content_type_detected=detected_type,
                declared_content_type=declared_content_type,
                file_extension=extension,
                file_size_bytes=staged.size_bytes,
                sha256_hash=staged.sha256_hash,
                category=category,
                storage_status="stored",
                malware_scan_status=malware_scan_status,
                uploaded_by=principal.subject_id,
            )
            session.add(document)
            DocumentProcessingRepository.enqueue(
                session,
                workspace_id=principal.workspace_id,
                document=document,
                maximum_attempts=settings.document_processing_max_attempts,
                pipeline_version=PIPELINE_VERSION,
            )
            case.version += 1
            case.updated_by = principal.subject_id
            record_case_event(
                session,
                workspace_id=principal.workspace_id,
                case_id=case_id,
                actor_subject_id=principal.subject_id,
                event_type="document.uploaded",
                metadata={"document_id": str(document_id)},
            )
            session.commit()
            session.refresh(document)
            return document
        except IntegrityError as exc:
            session.rollback()
            if storage_key:
                storage.remove(storage_key)
            raise AppError(409, "DOCUMENT_CONFLICT", "The document could not be attached.") from exc
        except Exception as exc:
            session.rollback()
            if storage_key:
                storage.remove(storage_key)
            if isinstance(exc, AppError):
                raise
            raise AppError(500, "DOCUMENT_PERSISTENCE_FAILED", "The document could not be saved.") from exc
    finally:
        staged.path.unlink(missing_ok=True)


def upload_policy_document(
    session: Session,
    principal: Principal,
    storage: StorageBackend,
    scanner: MalwareScanner,
    settings: Settings,
    *,
    policy_id: UUID,
    version_id: UUID,
    filename: str,
    declared_content_type: str | None,
    source,
    category: str,
) -> Document:
    policy = PolicyRepository.get(session, principal.workspace_id, policy_id, lock=True)
    version = session.scalar(
        select(PolicyVersion).where(
            PolicyVersion.workspace_id == principal.workspace_id,
            PolicyVersion.policy_id == policy_id,
            PolicyVersion.id == version_id,
        ).with_for_update()
    )
    if policy is None or version is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if policy.status != "draft" or version.status != "draft":
        raise AppError(409, "POLICY_VERSION_IMMUTABLE", "Documents can only be attached to a draft policy version.")
    try:
        safe_name, extension = validate_upload_filename(filename)
    except UploadValidationError as exc:
        raise AppError(400, "INVALID_UPLOAD", str(exc)) from exc

    count, current_bytes = DocumentRepository.totals_for_policy_version(
        session, principal.workspace_id, version_id
    )
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    version_limit = settings.max_case_storage_mb * 1024 * 1024
    if count >= settings.max_files_per_case:
        raise AppError(413, "POLICY_FILE_LIMIT", "The policy version has reached its document count limit.")
    try:
        staged = storage.stage(source, max_bytes)
    except UploadTooLargeError as exc:
        raise AppError(413, "UPLOAD_TOO_LARGE", "The document exceeds the configured size limit.") from exc
    except ValueError as exc:
        raise AppError(400, "INVALID_UPLOAD", str(exc)) from exc

    storage_key = None
    try:
        if current_bytes + staged.size_bytes > version_limit:
            raise AppError(413, "POLICY_STORAGE_LIMIT", "The policy version has reached its storage limit.")
        try:
            detected_type = validate_staged_file(staged.path, extension, declared_content_type)
        except UploadValidationError as exc:
            raise AppError(400, "INVALID_UPLOAD", str(exc)) from exc
        malware_scan_status = _scan_staged_file(scanner, staged.path)
        if DocumentRepository.has_policy_duplicate(
            session, principal.workspace_id, version_id, staged.sha256_hash
        ):
            raise AppError(409, "DUPLICATE_DOCUMENT", "This document is already attached to the policy version.")

        document_id = uuid4()
        try:
            storage_key = storage.finalize(
                staged,
                principal.workspace_id,
                "policy-version",
                version_id,
                document_id,
            )
            document = Document(
                id=document_id,
                workspace_id=principal.workspace_id,
                case_id=None,
                policy_version_id=version_id,
                original_filename=safe_name,
                safe_display_filename=safe_name,
                storage_key=storage_key,
                content_type_detected=detected_type,
                declared_content_type=declared_content_type,
                file_extension=extension,
                file_size_bytes=staged.size_bytes,
                sha256_hash=staged.sha256_hash,
                category=category,
                storage_status="stored",
                malware_scan_status=malware_scan_status,
                uploaded_by=principal.subject_id,
            )
            session.add(document)
            DocumentProcessingRepository.enqueue(
                session,
                workspace_id=principal.workspace_id,
                document=document,
                maximum_attempts=settings.document_processing_max_attempts,
                pipeline_version=PIPELINE_VERSION,
            )
            session.commit()
            session.refresh(document)
            return document
        except IntegrityError as exc:
            session.rollback()
            if storage_key:
                storage.remove(storage_key)
            raise AppError(409, "DOCUMENT_CONFLICT", "The document could not be attached.") from exc
        except Exception as exc:
            session.rollback()
            if storage_key:
                storage.remove(storage_key)
            if isinstance(exc, AppError):
                raise
            raise AppError(500, "DOCUMENT_PERSISTENCE_FAILED", "The document could not be saved.") from exc
    finally:
        staged.path.unlink(missing_ok=True)


def delete_document(
    session: Session,
    principal: Principal,
    storage: StorageBackend,
    document_id: UUID,
) -> None:
    document = DocumentRepository.get_for_workspace(session, principal.workspace_id, document_id)
    if document is None:
        raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
    if document.case_id is not None:
        case = CaseRepository.get(session, principal.workspace_id, document.case_id, lock=True)
        if case is None or (principal.role == "submitter" and case.created_by != principal.subject_id):
            raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
        if case.status != "draft":
            raise AppError(409, "CASE_NOT_DRAFT", "Documents can only be removed from draft cases.")
        record_case_event(
            session,
            workspace_id=principal.workspace_id,
            case_id=case.id,
            actor_subject_id=principal.subject_id,
            event_type="document.deleted",
            metadata={"document_id": str(document.id)},
        )
    elif document.policy_version_id is not None:
        if principal.role not in {"owner", "admin"}:
            raise AppError(404, "NOT_FOUND", "The requested resource was not found.")
        version = session.scalar(
            select(PolicyVersion).where(
                PolicyVersion.workspace_id == principal.workspace_id,
                PolicyVersion.id == document.policy_version_id,
            )
        )
        if version is None or version.status != "draft":
            raise AppError(409, "POLICY_VERSION_IMMUTABLE", "Documents can only be removed from a draft policy version.")

    storage_key = document.storage_key
    document.deleted_at = datetime.now(UTC)
    document.storage_status = "delete_pending"
    session.commit()
    try:
        storage.remove(storage_key)
    except (OSError, ValueError):
        return
    document.storage_status = "deleted"
    session.commit()