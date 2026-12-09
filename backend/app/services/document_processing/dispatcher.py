import hashlib
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.models import Document
from ...storage.base import StorageBackend
from .extractor import extract_structured_document
from .image_processor import process_image
from .ocr import OcrAdapter
from .ocr.rapidocr import RapidOcrAdapter
from .pdf_processor import OcrThresholds, process_pdf
from .spreadsheet_processor import process_csv, process_xls, process_xlsx
from .types import DocumentProcessingError, ProcessingPage, ProcessingResult
from .validation import validate_extraction

PIPELINE_VERSION = "phase4-v1"
SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".csv", ".xlsx", ".xls"}


@dataclass(frozen=True)
class ProcessingLimits:
    max_pages: int = 100
    max_characters: int = 1_000_000
    max_image_pixels: int = 20_000_000
    max_spreadsheet_rows: int = 10_000
    max_spreadsheet_columns: int = 128


def _file_checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(64 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _method_for_pages(pages: list[ProcessingPage]) -> str:
    methods = {page.extraction_method for page in pages}
    if len(methods) > 1:
        return "mixed"
    return next(iter(methods), "unknown")


def process_document(
    document_id: UUID,
    workspace_id: UUID,
    session: Session,
    storage: StorageBackend,
    ocr: OcrAdapter | None = None,
    thresholds: OcrThresholds | None = None,
    limits: ProcessingLimits | None = None,
) -> ProcessingResult:
    limits = limits or ProcessingLimits()
    document = session.scalar(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.id == document_id,
            Document.deleted_at.is_(None),
            Document.storage_status == "stored",
        )
    )
    if document is None:
        raise DocumentProcessingError("DOCUMENT_NOT_FOUND", "The document is unavailable.")
    if document.file_extension.lower() not in SUPPORTED_EXTENSIONS:
        raise DocumentProcessingError(
            "UNSUPPORTED_DOCUMENT_TYPE", "The document format is not supported."
        )
    try:
        path = storage.resolve(document.storage_key)
    except ValueError as exc:
        raise DocumentProcessingError("INVALID_STORAGE_REFERENCE", "The document is unavailable.") from exc
    if not path.is_file():
        raise DocumentProcessingError("DOCUMENT_FILE_MISSING", "The document file is unavailable.")
    if _file_checksum(path) != document.sha256_hash:
        raise DocumentProcessingError(
            "DOCUMENT_CHECKSUM_MISMATCH", "The stored document failed its integrity check."
        )

    extension = document.file_extension.lower()
    if extension == ".pdf":
        pages = process_pdf(
            path,
            ocr or RapidOcrAdapter(),
            thresholds,
            max_pages=limits.max_pages,
            max_characters=limits.max_characters,
        )
    elif extension in {".png", ".jpg", ".jpeg"}:
        pages = process_image(
            path,
            ocr or RapidOcrAdapter(),
            limits.max_image_pixels,
            limits.max_characters,
        )
    elif extension == ".csv":
        pages = process_csv(
            path,
            limits.max_spreadsheet_rows,
            limits.max_spreadsheet_columns,
            limits.max_characters,
        )
    elif extension == ".xlsx":
        pages = process_xlsx(
            path,
            limits.max_spreadsheet_rows,
            limits.max_spreadsheet_columns,
            limits.max_characters,
        )
    else:
        pages = process_xls(
            path,
            limits.max_spreadsheet_rows,
            limits.max_spreadsheet_columns,
            limits.max_characters,
        )

    for index, page in enumerate(pages, start=1):
        if page.page_number != index:
            pages[index - 1] = ProcessingPage(
                page_number=index,
                extracted_text=page.extracted_text,
                extraction_method=page.extraction_method,
                metadata=page.metadata,
                ocr_engine=page.ocr_engine,
                ocr_engine_version=page.ocr_engine_version,
            )
    method = _method_for_pages(pages)
    extraction = extract_structured_document(
        pages, document_id, processing_method=method
    )
    validation_results = validate_extraction(extraction)
    warnings = tuple(
        result["code"]
        for result in validation_results
        if result.get("status") in {"invalid", "needs_review"}
    )
    if any(
        cell.get("formula_result_available") is False
        for page in pages
        for row in page.metadata.get("rows", [])
        for cell in row.get("cells", [])
    ):
        warnings += ("formula_result_unavailable",)
    return ProcessingResult(pages=pages, extraction=extraction, warnings=warnings)
