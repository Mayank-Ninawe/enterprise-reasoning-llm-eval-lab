import re
from decimal import Decimal
from uuid import UUID

from .normalization import normalize_currency, normalize_text, parse_date, parse_decimal
from .types import ProcessingPage

_AMOUNT = r"(?P<amount>[-+]?\(?\d[\d,]*(?:\.\d{1,4})?\)?)"
_CURRENCY_CODES = "USD|INR|EUR|GBP|JPY|CAD|AUD|CHF|CNY|NZD"
_AMOUNT_CURRENCY = rf"(?:{_CURRENCY_CODES}|[$€£₹])"
_AMOUNT_SEPARATOR = r"(?:[ \t]*[:=#-][ \t]*|[ \t]+)"
_MONEY_LABELS = {
    "subtotal": re.compile(
        rf"\bsub[ \t-]?total\b{_AMOUNT_SEPARATOR}(?:{_AMOUNT_CURRENCY}[ \t]*)?{_AMOUNT}",
        re.IGNORECASE,
    ),
    "tax_amount": re.compile(
        rf"\b(?:tax|gst|vat)\b{_AMOUNT_SEPARATOR}(?:{_AMOUNT_CURRENCY}[ \t]*)?{_AMOUNT}",
        re.IGNORECASE,
    ),
    "tip_amount": re.compile(
        rf"\btip\b{_AMOUNT_SEPARATOR}(?:{_AMOUNT_CURRENCY}[ \t]*)?{_AMOUNT}",
        re.IGNORECASE,
    ),
    "total_amount": re.compile(
        rf"\b(?:grand[ \t]+total|total[ \t]+(?:amount|due)|amount[ \t]+due|total)\b"
        rf"{_AMOUNT_SEPARATOR}(?:{_AMOUNT_CURRENCY}[ \t]*)?{_AMOUNT}",
        re.IGNORECASE,
    ),
}
_DATE_VALUE = (
    r"\d{4}[/-]\d{1,2}[/-]\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
    r"\d{1,2}[ \t]+[A-Za-z]+[ \t]+\d{4}|[A-Za-z]+[ \t]+\d{1,2},?[ \t]+\d{4}"
)
_DATE_LABEL = re.compile(
    rf"(?im)^[ \t]*(?:transaction[ \t]+date|purchase[ \t]+date|"
    rf"date[ \t]+of[ \t]+(?:transaction|purchase))\s*[:#=-]?[ \t]*(?P<value>{_DATE_VALUE})"
)
_RECEIPT_DATE_LABEL = re.compile(
    rf"(?im)^[ \t]*date\s*[:#=-]?[ \t]*(?P<value>{_DATE_VALUE})"
)
_DOCUMENT_NUMBER = {
    "invoice_number": re.compile(r"\binvoice[ \t]*(?:number|no\.?|#)[ \t]*[:#-]?[ \t]*([A-Z0-9][A-Z0-9/-]{1,39})", re.IGNORECASE),
    "receipt_number": re.compile(r"\breceipt[ \t]*(?:number|no\.?|#)[ \t]*[:#-]?[ \t]*([A-Z0-9][A-Z0-9/-]{1,39})", re.IGNORECASE),
    "due_date": re.compile(
        rf"(?im)^[ \t]*due[ \t]+date[ \t]*[:#=-]?[ \t]*(?P<value>{_DATE_VALUE})"
    ),
}
_INVOICE_DATE = re.compile(
    rf"(?im)^[ \t]*invoice[ \t]+date[ \t]*[:#=-]?[ \t]*(?P<value>{_DATE_VALUE})"
)
_CURRENCY = re.compile(
    rf"\b(?:currency[ \t]*[:=][ \t]*)?(?P<code>{_CURRENCY_CODES})\b"
    r"|(?<![A-Za-z])(?P<symbol>[€£₹])(?![A-Za-z])",
    re.IGNORECASE,
)
_MERCHANT = re.compile(r"^[ \t]*(?:merchant|supplier|vendor)[ \t]*[:=][ \t]*(.{2,120}?)[ \t]*$", re.IGNORECASE | re.MULTILINE)
_MERCHANT_HEADER = re.compile(
    r"(?im)^[ \t]*(?!(?:merchant|supplier|vendor)[ \t]*[:=])"
    r"(?P<merchant>[^\r\n]{2,120}?)[ \t]*\r?\n"
    r"(?:[ \t]*\r?\n){0,2}[ \t]*(?:tax[ \t]+invoice|invoice|receipt)\b"
)


def build_field_evidence(
    document_id: UUID,
    page: ProcessingPage,
    start: int,
    end: int,
) -> dict:
    if start < 0 or end <= start or end > len(page.extracted_text):
        raise ValueError("Evidence offsets are outside the stored page text.")
    quote = page.extracted_text[start:end]
    evidence = {
        "document_id": str(document_id),
        "page_number": page.page_number,
        "source_type": (
            "spreadsheet"
            if page.extraction_method == "spreadsheet"
            else "ocr" if page.extraction_method == "ocr" else "digital_text"
        ),
        "source_quote": quote,
        "character_start": start,
        "character_end": end,
        "bounding_box": None,
    }
    if page.extraction_method == "spreadsheet":
        line_start = page.extracted_text.rfind("\n", 0, start) + 1
        line_number = page.extracted_text.count("\n", 0, start)
        row = page.metadata.get("rows", [])[line_number:line_number + 1]
        if row:
            row_metadata = row[0]
            evidence["sheet_name"] = page.metadata.get("sheet_name")
            evidence["row_number"] = row_metadata.get("row_number")
            column_index = page.extracted_text[line_start:start].count(" | ")
            if row_metadata.get("columns"):
                column_index = min(column_index, len(row_metadata["columns"]) - 1)
                evidence["column_name"] = row_metadata["columns"][column_index].get("column_name")
            cells = row_metadata.get("cells", [])
            if cells:
                cell_index = min(column_index, len(cells) - 1)
                evidence["cell_reference"] = cells[cell_index].get("cell")
    elif page.extraction_method == "ocr":
        matching_lines = [
            line
            for line in page.metadata.get("ocr_lines", [])
            if line.get("text") and line["text"] in quote
        ]
        scores = [
            line["confidence"]
            for line in matching_lines
            if isinstance(line.get("confidence"), (int, float))
        ]
        if scores:
            evidence["ocr_confidence"] = sum(scores) / len(scores)
        boxes = [line.get("bounding_box") for line in matching_lines if line.get("bounding_box")]
        if boxes:
            evidence["bounding_box"] = boxes[0]
    return evidence


def _field(
    value,
    normalized_value,
    status: str,
    evidence: list[dict] | None = None,
    confidence: float | None = None,
) -> dict:
    return {
        "value": value,
        "normalized_value": normalized_value,
        "status": status,
        "confidence_score": confidence,
        "confidence_type": "heuristic" if confidence is not None else None,
        "evidence": evidence or [],
    }


def _candidates(pages, document_id, pattern, normalize):
    results = []
    for page in pages:
        for match in pattern.finditer(page.extracted_text):
            raw = match.group(match.lastindex or 0)
            normalized = normalize(raw)
            if normalized is None:
                continue
            results.append((raw, normalized, build_field_evidence(document_id, page, *match.span())))
    return results


def _single_or_conflict(candidates) -> dict:
    if not candidates:
        return _field(None, None, "not_found")
    values = {str(candidate[1]) for candidate in candidates}
    if len(values) > 1:
        return _field(
            [candidate[0] for candidate in candidates],
            None,
            "conflicting",
            [candidate[2] for candidate in candidates],
        )
    raw, normalized, _evidence = candidates[0]
    status = (
        "needs_review"
        if any(
            candidate[2].get("ocr_confidence") is not None
            and candidate[2]["ocr_confidence"] < 0.5
            for candidate in candidates
        )
        else "extracted"
    )
    return _field(raw, str(normalized), status, [candidate[2] for candidate in candidates], 0.75)


def _extract_money(pages, document_id, field_name) -> dict:
    candidates = []
    for page in pages:
        for match in _MONEY_LABELS[field_name].finditer(page.extracted_text):
            raw = match.group("amount")
            value = parse_decimal(raw)
            if value is None:
                continue
            candidates.append((raw, value, build_field_evidence(document_id, page, *match.span())))
    result = _single_or_conflict(candidates)
    if result["status"] == "extracted":
        result["normalized_value"] = format(Decimal(result["normalized_value"]), ".2f")
    return result


def _extract_dates(pages, document_id, document_type) -> dict:
    candidates = []
    ambiguous = []
    patterns = [_DATE_LABEL]
    if document_type == "receipt":
        patterns.append(_RECEIPT_DATE_LABEL)
    for page in pages:
        for pattern in patterns:
            for match in pattern.finditer(page.extracted_text):
                raw = match.group("value")
                parsed, needs_review = parse_date(raw)
                evidence = build_field_evidence(document_id, page, *match.span())
                if parsed is not None:
                    candidates.append((raw, parsed.isoformat(), evidence))
                elif needs_review:
                    ambiguous.append((raw, evidence))
    if candidates:
        return _single_or_conflict(candidates)
    if ambiguous:
        return _field(
            ambiguous[0][0],
            None,
            "needs_review",
            [candidate[1] for candidate in ambiguous],
            0.35,
        )
    return _field(None, None, "not_found")


def _extract_date_field(pages, document_id, pattern) -> dict:
    candidates = []
    ambiguous = []
    for page in pages:
        for match in pattern.finditer(page.extracted_text):
            raw = match.group("value")
            parsed, needs_review = parse_date(raw)
            evidence = build_field_evidence(document_id, page, *match.span())
            if parsed is not None:
                candidates.append((raw, parsed.isoformat(), evidence))
            elif needs_review:
                ambiguous.append((raw, evidence))
    if candidates:
        return _single_or_conflict(candidates)
    if ambiguous:
        return _field(ambiguous[0][0], None, "needs_review", [item[1] for item in ambiguous], 0.35)
    return _field(None, None, "not_found")


def _extract_number_field(pages, document_id, field_name: str) -> dict:
    candidates = _candidates(
        pages,
        document_id,
        _DOCUMENT_NUMBER[field_name],
        lambda value: normalize_text(value),
    )
    return _single_or_conflict(candidates)


def _extract_merchant(pages, document_id) -> dict:
    candidates = _candidates(pages, document_id, _MERCHANT, normalize_text)
    for page in pages:
        for match in _MERCHANT_HEADER.finditer(page.extracted_text):
            raw = normalize_text(match.group("merchant"))
            if (
                not re.search(r"[A-Za-z]", raw)
                or re.fullmatch(r"(?:tax\s+)?invoice|receipt|bill|statement", raw, re.IGNORECASE)
            ):
                continue
            start, end = match.span("merchant")
            candidates.append(
                (
                    raw,
                    raw,
                    build_field_evidence(document_id, page, start, end),
                )
            )
    if not candidates:
        return _field(None, None, "not_found")
    return _single_or_conflict(candidates)


def _extract_currency(pages, document_id) -> dict:
    candidates = []
    for page in pages:
        for match in _CURRENCY.finditer(page.extracted_text):
            raw = match.group("code") or match.group("symbol")
            normalized = normalize_currency(raw)
            if normalized is not None:
                candidates.append(
                    (
                        raw,
                        normalized,
                        build_field_evidence(document_id, page, *match.span()),
                    )
                )
    return _single_or_conflict(candidates)


def extract_structured_document(
    pages: list[ProcessingPage], document_id: UUID, *, processing_method: str
) -> dict:
    all_text = "\n".join(page.extracted_text for page in pages)
    lower_text = all_text.casefold()
    doc_type = "invoice" if "invoice" in lower_text else "receipt" if "receipt" in lower_text else None
    type_evidence = []
    if doc_type:
        for page in pages:
            match = re.search(re.escape(doc_type), page.extracted_text, re.IGNORECASE)
            if match:
                type_evidence.append(
                    build_field_evidence(document_id, page, *match.span())
                )
                break
    doc_type_field = _field(
        doc_type,
        doc_type,
        "extracted" if doc_type else "not_found",
        type_evidence,
        0.55 if doc_type else None,
    )
    fields = {
        "document_type": doc_type_field,
        "merchant_name": _extract_merchant(pages, document_id),
        "supplier_name": _field(None, None, "not_found"),
        "invoice_number": _extract_number_field(pages, document_id, "invoice_number"),
        "receipt_number": _extract_number_field(pages, document_id, "receipt_number"),
        "transaction_date": _extract_dates(pages, document_id, doc_type),
        "invoice_date": _extract_date_field(pages, document_id, _INVOICE_DATE),
        "due_date": _extract_date_field(pages, document_id, _DOCUMENT_NUMBER["due_date"]),
        "subtotal": _extract_money(pages, document_id, "subtotal"),
        "tax_amount": _extract_money(pages, document_id, "tax_amount"),
        "tip_amount": _extract_money(pages, document_id, "tip_amount"),
        "total_amount": _extract_money(pages, document_id, "total_amount"),
        "currency": _extract_currency(pages, document_id),
    }
    if not doc_type:
        fields["document_type"] = _field(None, None, "not_found")
    return {
        "schema_version": "1.0",
        "document_type": doc_type,
        "document_language": None,
        "page_count": len(pages),
        "processing_method": processing_method,
        "fields": fields,
        "line_items": [],
    }
