from dataclasses import dataclass
from pathlib import Path

import fitz
import numpy as np

from .ocr import OcrAdapter
from .types import DocumentProcessingError, ProcessingPage

MAX_PDF_PAGES = 100
MAX_DOCUMENT_CHARACTERS = 1_000_000


@dataclass(frozen=True)
class OcrThresholds:
    minimum_characters: int = 30
    minimum_words: int = 4
    minimum_meaningful_ratio: float = 0.6
    image_dominated_ratio: float = 0.65
    render_dpi: int = 180


@dataclass(frozen=True)
class OcrDecision:
    should_run: bool
    reason: str


def extract_pdf_metadata(path: Path, max_pages: int = MAX_PDF_PAGES) -> dict:
    try:
        with fitz.open(path) as document:
            if document.is_encrypted:
                raise DocumentProcessingError("ENCRYPTED_PDF", "Encrypted PDFs are not supported.")
            if document.page_count > max_pages:
                raise DocumentProcessingError("PDF_PAGE_LIMIT", "The PDF exceeds the page limit.")
            if document.page_count == 0:
                raise DocumentProcessingError("EMPTY_PDF", "The PDF contains no pages.")
            return {
                "page_count": document.page_count,
                "metadata": document.metadata or {},
                "encrypted": document.is_encrypted,
            }
    except DocumentProcessingError:
        raise
    except (fitz.FileDataError, OSError, ValueError) as exc:
        raise DocumentProcessingError("INVALID_PDF", "The PDF could not be opened.") from exc


def should_run_ocr(
    page_text: str,
    page_metadata: dict,
    configurable_thresholds: OcrThresholds | None = None,
) -> OcrDecision:
    thresholds = configurable_thresholds or OcrThresholds()
    visible = [character for character in page_text if not character.isspace()]
    meaningful = sum(character.isalnum() for character in visible)
    meaningful_ratio = meaningful / len(visible) if visible else 0.0
    words = len(page_text.split())
    if (
        len(visible) >= thresholds.minimum_characters
        and words >= thresholds.minimum_words
        and meaningful_ratio >= thresholds.minimum_meaningful_ratio
    ):
        return OcrDecision(False, "digital_text_sufficient")
    if page_metadata.get("image_coverage", 0.0) >= thresholds.image_dominated_ratio:
        return OcrDecision(True, "image_dominated_page")
    if not visible:
        return OcrDecision(True, "no_extractable_text")
    return OcrDecision(True, "insufficient_text_content")


def extract_pdf_page_text(page) -> str:
    return page.get_text("text", sort=True)


def _image_coverage(page) -> float:
    page_area = float(page.rect.width * page.rect.height)
    if page_area <= 0:
        return 0.0
    covered = 0.0
    for image in page.get_images(full=True):
        xref = image[0]
        for rectangle in page.get_image_rects(xref):
            intersection = rectangle & page.rect
            if not intersection.is_empty:
                covered += float(intersection.width * intersection.height)
    return min(covered / page_area, 1.0)


def process_pdf(
    path: Path,
    ocr: OcrAdapter,
    thresholds: OcrThresholds | None = None,
    *,
    max_pages: int = MAX_PDF_PAGES,
    max_characters: int = MAX_DOCUMENT_CHARACTERS,
) -> list[ProcessingPage]:
    try:
        document = fitz.open(path)
    except (fitz.FileDataError, OSError, ValueError) as exc:
        raise DocumentProcessingError("INVALID_PDF", "The PDF could not be opened.") from exc
    with document:
        if document.is_encrypted:
            raise DocumentProcessingError("ENCRYPTED_PDF", "Encrypted PDFs are not supported.")
        if document.page_count > max_pages:
            raise DocumentProcessingError("PDF_PAGE_LIMIT", "The PDF exceeds the page limit.")
        if document.page_count == 0:
            raise DocumentProcessingError("EMPTY_PDF", "The PDF contains no pages.")
        results: list[ProcessingPage] = []
        total_characters = 0
        for index, page in enumerate(document):
            text = extract_pdf_page_text(page)
            metadata = {
                "width": float(page.rect.width),
                "height": float(page.rect.height),
                "image_coverage": _image_coverage(page),
            }
            decision = should_run_ocr(text, metadata, thresholds)
            method = "digital_text"
            engine_name = None
            engine_version = None
            if decision.should_run:
                dpi = (thresholds or OcrThresholds()).render_dpi
                pixmap = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
                image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                    pixmap.height, pixmap.width, pixmap.n
                )
                lines = ocr.recognize(image)
                text = "\n".join(line.text for line in lines)
                metadata["ocr_decision_reason"] = decision.reason
                metadata["ocr_lines"] = [
                    {"text": line.text, "confidence": line.confidence, "bounding_box": line.bounding_box}
                    for line in lines
                ]
                method = "ocr"
                engine_name = ocr.engine_name
                engine_version = ocr.engine_version
            else:
                metadata["ocr_decision_reason"] = decision.reason
            total_characters += len(text)
            if total_characters > max_characters:
                raise DocumentProcessingError(
                    "DOCUMENT_TEXT_LIMIT", "The extracted text exceeds the document limit."
                )
            results.append(
                ProcessingPage(
                    page_number=index + 1,
                    extracted_text=text,
                    extraction_method=method,
                    metadata=metadata,
                    ocr_engine=engine_name,
                    ocr_engine_version=engine_version,
                )
            )
        return results
