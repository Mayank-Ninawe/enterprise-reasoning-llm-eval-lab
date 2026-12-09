import logging
from uuid import uuid4

from sqlalchemy.orm import sessionmaker

from ...core.config import Settings
from ...repositories.document_processing_repository import DocumentProcessingRepository
from ...storage import LocalStorage
from .dispatcher import PIPELINE_VERSION, ProcessingLimits, process_document
from .ocr import OcrError, OcrUnavailableError, RapidOcrAdapter
from .pdf_processor import OcrThresholds
from .types import DocumentProcessingError
from .validation import validate_extraction

logger = logging.getLogger(__name__)


def process_one(
    factory: sessionmaker,
    storage: LocalStorage,
    settings: Settings,
    worker_id: str,
    ocr: RapidOcrAdapter,
) -> bool:
    with factory() as session:
        job = DocumentProcessingRepository.claim_next_job(
            session,
            worker_id=worker_id,
            lease_seconds=settings.document_processing_lease_seconds,
        )
        if job is None:
            return False
        job_id = job.id
        workspace_id = job.workspace_id
        document_id = job.document_id
        attempt_count = job.attempt_count
        pipeline_version = job.pipeline_version

    try:
        with factory() as session:
            thresholds = OcrThresholds(
                minimum_characters=settings.document_processing_ocr_min_characters,
                minimum_words=settings.document_processing_ocr_min_words,
                minimum_meaningful_ratio=settings.document_processing_ocr_meaningful_ratio,
                image_dominated_ratio=settings.document_processing_ocr_image_coverage_ratio,
                render_dpi=settings.document_processing_ocr_render_dpi,
            )
            limits = ProcessingLimits(
                max_pages=settings.document_processing_max_pages,
                max_characters=settings.document_processing_max_characters,
                max_image_pixels=settings.document_processing_max_image_pixels,
                max_spreadsheet_rows=settings.document_processing_max_spreadsheet_rows,
                max_spreadsheet_columns=settings.document_processing_max_spreadsheet_columns,
            )
            result = process_document(
                document_id,
                workspace_id,
                session,
                storage,
                ocr,
                thresholds,
                limits,
            )
            validation_results = validate_extraction(result.extraction)
            saved = DocumentProcessingRepository.save_result(
                session,
                workspace_id=workspace_id,
                job_id=job_id,
                worker_id=worker_id,
                attempt_count=attempt_count,
                pages=result.pages,
                extraction=result.extraction,
                validation_results=validation_results,
                pipeline_version=pipeline_version or PIPELINE_VERSION,
                warnings=result.warnings,
            )
        if not saved:
            logger.warning("document_job_result_discarded job_id=%s", job_id)
        else:
            logger.info("document_job_completed job_id=%s", job_id)
    except DocumentProcessingError as exc:
        with factory() as session:
            DocumentProcessingRepository.mark_failure(
                session,
                workspace_id=workspace_id,
                job_id=job_id,
                worker_id=worker_id,
                attempt_count=attempt_count,
                error_code=exc.code,
                safe_message=exc.message,
                retryable=exc.retryable,
                retry_base_seconds=settings.document_processing_retry_base_seconds,
            )
        logger.warning(
            "document_job_failed job_id=%s error_code=%s retryable=%s",
            job_id,
            exc.code,
            exc.retryable,
        )
    except OcrUnavailableError:
        with factory() as session:
            DocumentProcessingRepository.mark_failure(
                session,
                workspace_id=workspace_id,
                job_id=job_id,
                worker_id=worker_id,
                attempt_count=attempt_count,
                error_code="OCR_UNAVAILABLE",
                safe_message="The local OCR engine is unavailable.",
                retryable=False,
                retry_base_seconds=settings.document_processing_retry_base_seconds,
            )
        logger.warning("document_job_failed job_id=%s error_code=OCR_UNAVAILABLE", job_id)
    except OcrError:
        with factory() as session:
            DocumentProcessingRepository.mark_failure(
                session,
                workspace_id=workspace_id,
                job_id=job_id,
                worker_id=worker_id,
                attempt_count=attempt_count,
                error_code="OCR_FAILED",
                safe_message="Local OCR could not process the document.",
                retryable=True,
                retry_base_seconds=settings.document_processing_retry_base_seconds,
            )
        logger.warning("document_job_failed job_id=%s error_code=OCR_FAILED", job_id)
    except (OSError, ValueError, TypeError, RuntimeError, ArithmeticError, LookupError) as exc:
        with factory() as session:
            DocumentProcessingRepository.mark_failure(
                session,
                workspace_id=workspace_id,
                job_id=job_id,
                worker_id=worker_id,
                attempt_count=attempt_count,
                error_code="PROCESSING_FAILED",
                safe_message="Document processing failed unexpectedly.",
                retryable=False,
                retry_base_seconds=settings.document_processing_retry_base_seconds,
            )
        logger.error(
            "document_job_failed job_id=%s exception_type=%s",
            job_id,
            type(exc).__name__,
        )
    return True


def run_worker(
    factory: sessionmaker,
    settings: Settings,
    *,
    once: bool = False,
    poll_interval: float | None = None,
    maximum_jobs: int | None = None,
    stop_event=None,
) -> int:
    import threading

    stop = stop_event or threading.Event()
    storage = LocalStorage(settings.upload_dir)
    worker_id = f"worker-{uuid4().hex}"
    ocr = RapidOcrAdapter()
    interval = poll_interval or settings.document_processing_poll_seconds
    processed = 0
    while not stop.is_set():
        if process_one(factory, storage, settings, worker_id, ocr):
            processed += 1
            if once or (maximum_jobs is not None and processed >= maximum_jobs):
                break
            continue
        if once:
            break
        stop.wait(interval)
    return processed
