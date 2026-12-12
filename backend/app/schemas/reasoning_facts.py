"""Immutable source snapshots and normalized fact contracts for reasoning."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .document_processing import FieldStatus

FactSource = Literal["claim", "document", "authoritative"]
EvidenceVerificationStatus = Literal["verified", "unverified", "unsupported"]


class FrozenSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class ClaimSnapshot(FrozenSchema):
    snapshot_id: UUID
    workspace_id: UUID
    case_id: UUID
    case_version: int = Field(ge=1)
    title: str
    requester_name: str
    merchant: str
    category: str
    amount: Decimal
    currency: str
    expense_date: date
    description: str | None
    captured_at: datetime | None = None


class EvidenceReference(FrozenSchema):
    document_id: UUID
    page_number: int = Field(gt=0)
    source_type: Literal["ocr", "digital_text", "spreadsheet"]
    source_quote: str
    character_start: int | None = Field(default=None, ge=0)
    character_end: int | None = Field(default=None, ge=0)
    sheet_name: str | None = None
    row_number: int | None = Field(default=None, ge=1)
    column_name: str | None = None
    cell_reference: str | None = None
    ocr_confidence: float | None = Field(default=None, ge=0, le=1)


class ExtractedFieldSnapshot(FrozenSchema):
    name: str
    value: str | tuple[str, ...] | None
    normalized_value: str | None
    status: FieldStatus
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    confidence_type: Literal["heuristic", "ocr", "calibrated"] | None = None
    evidence: tuple[EvidenceReference, ...] = ()
    validation_codes: tuple[str, ...] = ()


class DocumentSnapshot(FrozenSchema):
    document_id: UUID
    case_id: UUID
    sha256_hash: str | None = None
    document_type: str | None = None
    extraction_status: Literal[
        "queued", "processing", "retry_wait", "succeeded", "partial", "failed", "missing"
    ]
    processing_job_id: UUID | None = None
    extraction_id: UUID | None = None
    processing_job_checksum: str | None = None
    pipeline_version: str | None = None
    extraction_schema_version: str | None = None
    fields: tuple[ExtractedFieldSnapshot, ...] = ()


class EvidenceSnapshot(FrozenSchema):
    case_id: UUID
    inventory_complete: bool
    documents: tuple[DocumentSnapshot, ...] = ()
    captured_at: datetime | None = None


class ReasoningFact(FrozenSchema):
    fact_id: UUID
    field: str
    data_type: Literal["decimal", "date", "category", "text"]
    raw_value: str | None
    normalized_value: str | None
    source_type: FactSource
    source_id: UUID
    document_id: UUID | None = None
    page_number: int | None = Field(default=None, gt=0)
    source_quote: str | None = None
    character_start: int | None = Field(default=None, ge=0)
    character_end: int | None = Field(default=None, ge=0)
    cell_reference: str | None = None
    extraction_status: FieldStatus = "extracted"
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    confidence_type: Literal["heuristic", "ocr", "calibrated"] | None = None
    evidence_verification_status: EvidenceVerificationStatus = "unverified"
    conflict_group_id: UUID | None = None
    validation_codes: tuple[str, ...] = ()
    effective_start: date | None = None
    effective_end: date | None = None


class FactConflict(FrozenSchema):
    conflict_group_id: UUID
    field: str
    fact_ids: tuple[UUID, ...]
    normalized_values: tuple[str, ...]
    reason_code: str
    cross_source: bool = False


class FactComparison(FrozenSchema):
    conflicts: tuple[FactConflict, ...] = ()
    warnings: tuple[str, ...] = ()


class PeriodExpense(FrozenSchema):
    fact_id: UUID
    employee_id: str | None
    amount: Decimal
    currency: str
    expense_date: date
    source_type: FactSource
    evidence_verification_status: EvidenceVerificationStatus


class DocumentInventoryItem(FrozenSchema):
    document_id: UUID
    document_type: str | None
    extraction_status: Literal[
        "queued", "processing", "retry_wait", "succeeded", "partial", "failed", "missing"
    ]
    has_usable_evidence: bool = False
    conflicting_required_facts: bool = False


class EvaluationContext(FrozenSchema):
    inventory_complete: bool = False
    documents: tuple[DocumentInventoryItem, ...] = ()
    period_expenses: tuple[PeriodExpense, ...] = ()
    period_data_complete: bool = False
    unique_historical_policy_selection: bool = False
    approved_exception_rule_ids: tuple[str, ...] = ()
    approval_inventory_complete: bool = False
