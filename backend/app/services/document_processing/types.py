from dataclasses import dataclass, field
from typing import Any


class DocumentProcessingError(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False):
        self.code = code
        self.message = message
        self.retryable = retryable
        super().__init__(message)


@dataclass(frozen=True)
class ProcessingPage:
    page_number: int
    extracted_text: str
    extraction_method: str
    metadata: dict[str, Any] = field(default_factory=dict)
    ocr_engine: str | None = None
    ocr_engine_version: str | None = None


@dataclass(frozen=True)
class ProcessingResult:
    pages: list[ProcessingPage]
    extraction: dict[str, Any]
    pipeline_version: str = "phase4-v1"
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class OcrLine:
    text: str
    confidence: float | None
    bounding_box: list[float] | None = None
