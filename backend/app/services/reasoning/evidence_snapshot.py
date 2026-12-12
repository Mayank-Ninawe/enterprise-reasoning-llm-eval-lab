from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from backend.app.schemas.reasoning_facts import (
    DocumentSnapshot,
    EvidenceReference,
    EvidenceSnapshot,
    ExtractedFieldSnapshot,
)

_FIELD_NAMES = {
    "document_type": "document_type",
    "merchant_name": "merchant_name",
    "transaction_date": "transaction_date",
    "invoice_date": "invoice_date",
    "due_date": "due_date",
    "subtotal": "subtotal",
    "tax_amount": "tax_amount",
    "tip_amount": "tip_amount",
    "total_amount": "total_amount",
    "currency": "currency",
}
_PROCESSING_STATES = {
    "queued", "processing", "retry_wait", "succeeded", "partial", "failed", "missing"
}
_FIELD_STATES = {"extracted", "not_found", "needs_review", "conflicting", "invalid"}


def _read(source: Any, name: str, default: Any = None) -> Any:
    if isinstance(source, Mapping):
        return source.get(name, default)
    return getattr(source, name, default)


def _uuid(value: Any, name: str, *, optional: bool = False) -> UUID | None:
    if value is None and optional:
        return None
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError(f"{name} must be a UUID.") from error


def _evidence(
    raw: Mapping[str, Any],
    document_id: UUID,
    page_texts: Mapping[tuple[UUID, int], str],
) -> tuple[EvidenceReference | None, str | None]:
    if _uuid(raw.get("document_id"), "evidence.document_id") != document_id:
        return None, "EVIDENCE_DOCUMENT_MISMATCH"
    quote = raw.get("source_quote")
    page = raw.get("page_number")
    source_type = raw.get("source_type", "digital_text")
    cell_reference = raw.get("cell_reference")
    sheet_name = raw.get("sheet_name")
    if not isinstance(quote, str) or not quote:
        return None, "EVIDENCE_PROVENANCE_MISSING"
    if source_type == "spreadsheet":
        if not isinstance(sheet_name, str) or not sheet_name or not isinstance(cell_reference, str) or not cell_reference:
            return None, "EVIDENCE_PROVENANCE_MISSING"
        page = page if isinstance(page, int) and page > 0 else 1
    elif not isinstance(page, int) or page < 1:
        return None, "EVIDENCE_PROVENANCE_MISSING"
    start, end = raw.get("character_start"), raw.get("character_end")
    page_text = page_texts.get((document_id, page))
    if start is not None or end is not None:
        if not isinstance(start, int) or not isinstance(end, int) or end <= start:
            return None, "EVIDENCE_OFFSETS_INVALID"
        if page_text is not None and page_text[start:end] != quote:
            return None, "EVIDENCE_OFFSET_MISMATCH"
    return EvidenceReference(
        document_id=document_id,
        page_number=page,
        source_type=source_type,
        source_quote=quote,
        character_start=start,
        character_end=end,
        sheet_name=raw.get("sheet_name"),
        row_number=raw.get("row_number"),
        column_name=raw.get("column_name"),
        cell_reference=raw.get("cell_reference"),
        ocr_confidence=raw.get("ocr_confidence"),
    ), None


def create_evidence_snapshot(
    case_id: UUID,
    documents: tuple[Any, ...] | list[Any],
    *,
    inventory_complete: bool = False,
    page_texts: Mapping[tuple[UUID, int], str] | None = None,
) -> EvidenceSnapshot:
    """Freeze document/extraction provenance without deriving identity or approval facts."""
    page_texts = page_texts or {}
    frozen_documents: list[DocumentSnapshot] = []
    seen: set[UUID] = set()
    for source in documents:
        document_id = _uuid(_read(source, "document_id", _read(source, "id")), "document_id")
        if document_id in seen:
            raise ValueError("Evidence snapshot cannot contain a document more than once.")
        seen.add(document_id)
        parent_id = _uuid(_read(source, "case_id", case_id), "case_id")
        if parent_id != case_id:
            raise ValueError("Evidence snapshot cannot mix documents from different cases.")

        extraction = _read(source, "extraction_data", _read(source, "extraction", {})) or {}
        extraction_fields = _read(extraction, "fields", {}) or {}
        job = _read(source, "processing_job", {}) or {}
        status = _read(source, "processing_status", _read(job, "status", None))
        if status is None:
            status = "succeeded" if extraction else "missing"
        if status not in _PROCESSING_STATES:
            status = "missing"
        extraction_status = _read(extraction, "status")
        if extraction_status in {"succeeded", "partial"}:
            status = extraction_status

        field_snapshots = []
        validation_codes: dict[str, list[str]] = {}
        for name in _FIELD_NAMES:
            field = _read(extraction_fields, name)
            if field is None and name == "document_type":
                value = _read(extraction, "document_type")
                if value is not None:
                    field = {"value": value, "normalized_value": value, "status": "extracted"}
            if field is None:
                continue
            field_status = _read(field, "status", "not_found")
            if field_status not in _FIELD_STATES:
                field_status = "invalid"
            evidence_items = _read(field, "evidence", ()) or ()
            evidence_snapshots = []
            codes = []
            for item in evidence_items:
                try:
                    reference, code = _evidence(item, document_id, page_texts)
                except (TypeError, ValueError):
                    reference, code = None, "EVIDENCE_PROVENANCE_INVALID"
                if reference is not None:
                    evidence_snapshots.append(reference)
                if code:
                    codes.append(code)
            if codes:
                validation_codes[name] = codes
                if field_status == "extracted":
                    field_status = "needs_review"
            raw_value = _read(field, "value")
            if isinstance(raw_value, list):
                raw_value = tuple(str(value) for value in raw_value)
            elif raw_value is not None:
                raw_value = str(raw_value)
            field_snapshots.append(
                ExtractedFieldSnapshot(
                    name=name,
                    value=raw_value,
                    normalized_value=(
                        str(_read(field, "normalized_value"))
                        if _read(field, "normalized_value") is not None
                        else None
                    ),
                    status=field_status,
                    confidence_score=_read(field, "confidence_score"),
                    confidence_type=_read(field, "confidence_type"),
                    evidence=tuple(evidence_snapshots),
                    validation_codes=tuple(codes),
                )
            )

        frozen_documents.append(
            DocumentSnapshot(
                document_id=document_id,
                case_id=case_id,
                sha256_hash=_read(source, "sha256_hash"),
                document_type=_read(extraction, "document_type"),
                extraction_status=status,
                processing_job_id=_uuid(
                    _read(source, "processing_job_id", _read(job, "id")),
                    "processing_job_id",
                    optional=True,
                ),
                extraction_id=_uuid(_read(source, "extraction_id"), "extraction_id", optional=True),
                processing_job_checksum=_read(source, "input_checksum", _read(job, "input_checksum")),
                pipeline_version=_read(source, "pipeline_version", _read(job, "pipeline_version")),
                extraction_schema_version=_read(extraction, "schema_version"),
                fields=tuple(field_snapshots),
            )
        )
    return EvidenceSnapshot(
        case_id=case_id,
        inventory_complete=inventory_complete,
        documents=tuple(frozen_documents),
    )
