from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import NAMESPACE_URL, UUID, uuid5

from backend.app.schemas.policy_rule_ast import (
    FIELD_REGISTRY,
    validate_currency_code,
    validate_decimal_value,
)
from backend.app.schemas.reasoning_facts import (
    ClaimSnapshot,
    EvidenceSnapshot,
    ReasoningFact,
)

_CLAIM_FIELDS = {
    "claim.currency": "currency",
    "claim.amount": "amount",
    "claim.expense_date": "expense_date",
    "claim.category": "category",
    "claim.merchant": "merchant",
    "claim.description": "description",
}
_DOCUMENT_FIELDS = {
    "document_type": "receipt.document_type",
    "merchant_name": "receipt.merchant_name",
    "transaction_date": "receipt.transaction_date",
    "invoice_date": "receipt.invoice_date",
    "due_date": "receipt.due_date",
    "subtotal": "receipt.subtotal",
    "tax_amount": "receipt.tax_amount",
    "tip_amount": "receipt.tip_amount",
    "total_amount": "receipt.total_amount",
    "currency": "receipt.currency",
}
_DECIMAL_RE = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")


def _clean_text(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip()


def _currency_by_source(
    facts: list[ReasoningFact], field: str, source_id: UUID
) -> str | None:
    candidates = [
        fact.normalized_value
        for fact in facts
        if fact.field == field
        and fact.source_id == source_id
        and fact.normalized_value is not None
        and fact.extraction_status == "extracted"
    ]
    distinct = set(candidates)
    return next(iter(distinct)) if len(distinct) == 1 else None


def _normalize(
    field: str,
    raw: str | None,
    supplied_normalized: str | None,
    existing: list[ReasoningFact],
    source_id: UUID,
) -> tuple[str | None, tuple[str, ...]]:
    definition = FIELD_REGISTRY[field]
    candidate = supplied_normalized if supplied_normalized is not None else raw
    if candidate is None:
        return None, ("MISSING_NORMALIZED_VALUE",)
    if definition.data_type == "decimal":
        if not isinstance(candidate, str) or not _DECIMAL_RE.fullmatch(candidate):
            return None, ("INVALID_DECIMAL",)
        try:
            value = Decimal(candidate)
            if not value.is_finite():
                return None, ("INVALID_DECIMAL",)
            currency = None
            if definition.currency_field:
                currency = _currency_by_source(existing, definition.currency_field, source_id)
                if currency is None:
                    return None, ("MISSING_OR_CONFLICTING_CURRENCY",)
            validate_decimal_value(candidate, currency=currency, path=field)
        except (InvalidOperation, ValueError) as error:
            issue_codes = getattr(error, "issues", ())
            code = issue_codes[0].code if issue_codes else "INVALID_DECIMAL"
            return None, (code,)
        return candidate, ()
    if definition.data_type == "date":
        if not isinstance(candidate, str):
            return None, ("INVALID_DATE",)
        try:
            parsed = date.fromisoformat(candidate)
        except ValueError:
            return None, ("INVALID_DATE",)
        if parsed.isoformat() != candidate:
            return None, ("INVALID_DATE",)
        return candidate, ()
    if field in {"claim.currency", "receipt.currency"}:
        if not isinstance(candidate, str):
            return None, ("UNSUPPORTED_CURRENCY",)
        try:
            validate_currency_code(candidate)
        except ValueError as error:
            issues = getattr(error, "issues", ())
            return None, (issues[0].code if issues else "UNSUPPORTED_CURRENCY",)
        return candidate, ()
    if not isinstance(candidate, str):
        return None, ("INVALID_TEXT",)
    normalized = _clean_text(candidate)
    return (normalized, ()) if normalized else (None, ("INVALID_TEXT",))


def normalize_facts(
    claim: ClaimSnapshot,
    evidence: EvidenceSnapshot,
) -> tuple[ReasoningFact, ...]:
    if claim.case_id != evidence.case_id:
        raise ValueError("Claim and evidence snapshots must refer to the same case.")
    facts: list[ReasoningFact] = []
    for field, attr in _CLAIM_FIELDS.items():
        value = getattr(claim, attr)
        if value is None:
            continue
        raw = value.isoformat() if isinstance(value, date) else (
            format(value, "f") if isinstance(value, Decimal) else str(value)
        )
        normalized, codes = _normalize(field, raw, raw, facts, claim.snapshot_id)
        facts.append(
            ReasoningFact(
                fact_id=uuid5(NAMESPACE_URL, f"ruletrace:fact:{claim.snapshot_id}:{field}:claim"),
                field=field,
                data_type=FIELD_REGISTRY[field].data_type,
                raw_value=raw,
                normalized_value=normalized,
                source_type="claim",
                source_id=claim.snapshot_id,
                extraction_status="invalid" if codes else "extracted",
                evidence_verification_status="unverified",
                validation_codes=codes,
            )
        )

    for document in evidence.documents:
        for extracted in sorted(document.fields, key=lambda item: item.name != "currency"):
            field = _DOCUMENT_FIELDS.get(extracted.name)
            if field is None or FIELD_REGISTRY[field].availability != "implemented":
                continue
            if extracted.status == "not_found" and extracted.value is None:
                continue
            raw_values = extracted.value if isinstance(extracted.value, tuple) else (
                (extracted.value,) if extracted.value is not None else ()
            )
            if not raw_values:
                raw_values = (None,)
            for index, raw in enumerate(raw_values):
                source_evidence = (
                    extracted.evidence[index]
                    if len(raw_values) > 1 and index < len(extracted.evidence)
                    else extracted.evidence[0] if extracted.evidence else None
                )
                if raw is not None and not isinstance(raw, str):
                    raw = str(raw)
                supplied = extracted.normalized_value if len(raw_values) == 1 else None
                normalized, codes = _normalize(
                    field, raw, supplied, facts, document.document_id
                )
                status = extracted.status
                if codes:
                    status = "invalid"
                elif not source_evidence:
                    status = "needs_review"
                    codes = ("DOCUMENT_EVIDENCE_UNSUPPORTED",)
                elif document.extraction_status not in {"succeeded", "partial"}:
                    status = "needs_review"
                    codes = (f"DOCUMENT_EXTRACTION_{document.extraction_status.upper()}",)
                fact_id = uuid5(
                    NAMESPACE_URL,
                    f"ruletrace:fact:{document.document_id}:{field}:{index}:{raw}",
                )
                facts.append(
                    ReasoningFact(
                        fact_id=fact_id,
                        field=field,
                        data_type=FIELD_REGISTRY[field].data_type,
                        raw_value=raw,
                        normalized_value=normalized,
                        source_type="document",
                        source_id=document.document_id,
                        document_id=document.document_id,
                        page_number=source_evidence.page_number if source_evidence else None,
                        source_quote=source_evidence.source_quote if source_evidence else None,
                        character_start=source_evidence.character_start if source_evidence else None,
                        character_end=source_evidence.character_end if source_evidence else None,
                        cell_reference=source_evidence.cell_reference if source_evidence else None,
                        extraction_status=status,
                        confidence_score=extracted.confidence_score,
                        confidence_type=extracted.confidence_type,
                        evidence_verification_status=(
                            "unverified" if source_evidence else "unsupported"
                        ),
                        validation_codes=tuple(dict.fromkeys((*codes, *extracted.validation_codes))),
                    )
                )
    return tuple(facts)
