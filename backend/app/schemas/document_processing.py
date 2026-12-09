from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from .common import StrictModel

ProcessingStatus = Literal[
    "queued", "processing", "retry_wait", "succeeded", "partial", "failed"
]
FieldStatus = Literal["extracted", "not_found", "needs_review", "conflicting", "invalid"]


class EvidenceResponse(StrictModel):
    document_id: UUID
    page_number: int
    source_type: Literal["ocr", "digital_text", "spreadsheet"]
    source_quote: str
    character_start: int | None = None
    character_end: int | None = None
    bounding_box: list[float] | None = None
    ocr_confidence: float | None = Field(default=None, ge=0, le=1)
    sheet_name: str | None = None
    row_number: int | None = None
    column_name: str | None = None
    cell_reference: str | None = None


class ExtractionFieldResponse(StrictModel):
    value: str | list[str] | None
    normalized_value: str | None
    status: FieldStatus
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    confidence_type: Literal["heuristic", "ocr", "calibrated"] | None = None
    evidence: list[EvidenceResponse] = Field(default_factory=list)


class ExtractionFieldsResponse(StrictModel):
    document_type: ExtractionFieldResponse
    merchant_name: ExtractionFieldResponse
    supplier_name: ExtractionFieldResponse
    invoice_number: ExtractionFieldResponse
    receipt_number: ExtractionFieldResponse
    transaction_date: ExtractionFieldResponse
    invoice_date: ExtractionFieldResponse
    due_date: ExtractionFieldResponse
    subtotal: ExtractionFieldResponse
    tax_amount: ExtractionFieldResponse
    tip_amount: ExtractionFieldResponse
    total_amount: ExtractionFieldResponse
    currency: ExtractionFieldResponse


class LineItemResponse(StrictModel):
    description: ExtractionFieldResponse
    quantity: ExtractionFieldResponse
    unit_price: ExtractionFieldResponse
    line_total: ExtractionFieldResponse
    tax_amount: ExtractionFieldResponse


class ValidationResultResponse(StrictModel):
    code: str
    field: str | None = None
    status: Literal["invalid", "needs_review"]


class ExtractionDataResponse(StrictModel):
    schema_version: str
    document_type: str | None
    document_language: str | None
    page_count: int
    processing_method: str
    fields: ExtractionFieldsResponse
    line_items: list[LineItemResponse]


class ExtractionResponse(StrictModel):
    document_id: UUID
    processing_job_id: UUID
    status: Literal["succeeded", "partial"]
    extraction: ExtractionDataResponse
    validation_results: list[ValidationResultResponse]
    created_at: datetime


class ProcessingStatusResponse(StrictModel):
    document_id: UUID
    job_id: UUID
    status: ProcessingStatus
    attempt_count: int
    maximum_attempts: int
    page_count: int
    pipeline_version: str
    ocr_engine: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    next_attempt_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None


class ProcessRequest(StrictModel):
    retry_failed: bool = False
    reprocess: bool = False


class ProcessResponse(StrictModel):
    document_id: UUID
    job_id: UUID
    status: ProcessingStatus
