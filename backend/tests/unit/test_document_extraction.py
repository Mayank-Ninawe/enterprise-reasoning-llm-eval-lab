from uuid import uuid4

from backend.app.services.document_processing.extractor import (
    build_field_evidence,
    extract_structured_document,
)
from backend.app.services.document_processing.types import ProcessingPage


def test_amount_conflicts_are_preserved_with_exact_evidence_offsets():
    document_id = uuid4()
    text = "Total: 10.00\nGrand Total 12.00"
    page = ProcessingPage(1, text, "digital_text")

    extraction = extract_structured_document([page], document_id, processing_method="digital_text")
    total = extraction["fields"]["total_amount"]

    assert total["status"] == "conflicting"
    assert total["normalized_value"] is None
    for evidence in total["evidence"]:
        start, end = evidence["character_start"], evidence["character_end"]
        assert text[start:end] == evidence["source_quote"]
        assert evidence["document_id"] == str(document_id)


def test_missing_currency_is_not_inferred_from_currency_symbol():
    page = ProcessingPage(1, "Receipt\nTotal: $25.00", "digital_text")
    result = extract_structured_document([page], uuid4(), processing_method="digital_text")

    assert result["fields"]["currency"]["status"] == "not_found"
    assert result["fields"]["currency"]["value"] is None


def test_ambiguous_dates_require_review_and_preserve_evidence():
    page = ProcessingPage(1, "Transaction Date: 03/04/2026", "ocr")
    result = extract_structured_document([page], uuid4(), processing_method="ocr")
    field = result["fields"]["transaction_date"]

    assert field["status"] == "needs_review"
    assert field["normalized_value"] is None
    assert field["evidence"][0]["source_type"] == "ocr"


def test_unlabelled_merchant_header_is_extracted_from_document_text():
    page = ProcessingPage(1, "Northwind Coffee\nReceipt\nTotal: 12.50", "digital_text")
    result = extract_structured_document([page], uuid4(), processing_method="digital_text")
    merchant = result["fields"]["merchant_name"]

    assert merchant["status"] == "extracted"
    assert merchant["value"] == "Northwind Coffee"
    assert merchant["evidence"][0]["source_quote"] == "Northwind Coffee"
    assert merchant["evidence"][0]["page_number"] == 1


def test_merchant_is_not_inferred_without_document_evidence():
    claim = {"merchant": "Claim Store", "date": "2026-12-09", "currency": "INR"}
    page = ProcessingPage(1, "Receipt\nTotal: 21.60", "digital_text")
    result = extract_structured_document([page], uuid4(), processing_method="digital_text")
    fields = result["fields"]

    assert fields["merchant_name"]["value"] is None
    assert fields["merchant_name"]["status"] == "not_found"
    assert fields["transaction_date"]["value"] is None
    assert fields["currency"]["value"] is None
    assert fields["total_amount"]["normalized_value"] == "21.60"
    assert fields["merchant_name"]["value"] != claim["merchant"]
    assert fields["currency"]["value"] != claim["currency"]
    assert fields["transaction_date"]["value"] != claim["date"]


def test_dates_are_classified_by_their_explicit_labels():
    page = ProcessingPage(
        1,
        "Transaction Date: 2026-01-03\n"
        "Invoice Date: January 4, 2026\n"
        "Due Date: 13/01/2026",
        "digital_text",
    )
    fields = extract_structured_document(
        [page], uuid4(), processing_method="digital_text"
    )["fields"]

    assert fields["transaction_date"]["normalized_value"] == "2026-01-03"
    assert fields["invoice_date"]["normalized_value"] == "2026-01-04"
    assert fields["due_date"]["normalized_value"] == "2026-01-13"
    assert fields["transaction_date"]["evidence"][0]["source_quote"].startswith(
        "Transaction Date:"
    )
    assert fields["invoice_date"]["evidence"][0]["source_quote"].startswith(
        "Invoice Date:"
    )
    assert fields["due_date"]["evidence"][0]["source_quote"].startswith("Due Date:")


def test_standalone_date_is_transaction_date_only_for_receipts():
    receipt = ProcessingPage(1, "Receipt\nDate: 2026-01-03", "digital_text")
    invoice = ProcessingPage(1, "Invoice\nDate: 2026-01-03", "digital_text")
    receipt_fields = extract_structured_document(
        [receipt], uuid4(), processing_method="digital_text"
    )["fields"]
    invoice_fields = extract_structured_document(
        [invoice], uuid4(), processing_method="digital_text"
    )["fields"]

    assert receipt_fields["transaction_date"]["normalized_value"] == "2026-01-03"
    assert invoice_fields["transaction_date"]["status"] == "not_found"
    assert invoice_fields["invoice_date"]["status"] == "not_found"


def test_invoice_and_receipt_numbers_require_explicit_labels():
    page = ProcessingPage(
        1,
        "Invoice number: INV-2026-03\nReceipt no: RCPT-17",
        "digital_text",
    )
    fields = extract_structured_document(
        [page], uuid4(), processing_method="digital_text"
    )["fields"]

    assert fields["invoice_number"]["normalized_value"] == "INV-2026-03"
    assert fields["receipt_number"]["normalized_value"] == "RCPT-17"
    assert fields["invoice_number"]["evidence"][0]["source_quote"].startswith(
        "Invoice number:"
    )
    assert fields["receipt_number"]["evidence"][0]["source_quote"].startswith(
        "Receipt no:"
    )


def test_currency_codes_and_unambiguous_symbols_are_supported():
    fixtures = (
        ("Currency: USD", "USD"),
        ("Currency: INR", "INR"),
        ("Total: €25.00", "EUR"),
        ("Total: £25.00", "GBP"),
        ("Total: ₹25.00", "INR"),
    )
    for text, expected in fixtures:
        page = ProcessingPage(1, text, "digital_text")
        currency = extract_structured_document(
            [page], uuid4(), processing_method="digital_text"
        )["fields"]["currency"]

        assert currency["status"] == "extracted"
        assert currency["normalized_value"] == expected
        assert currency["evidence"][0]["source_quote"] in text
        assert currency["evidence"][0]["page_number"] == 1


def test_money_labels_do_not_cross_classify_subtotal_tax_tip_and_total():
    page = ProcessingPage(
        1,
        "Subtotal: INR 20.00\n"
        "Tax rate 8%\n"
        "Tax: 1.60\n"
        "Tip: $2.00\n"
        "Grand Total: $23.60",
        "digital_text",
    )
    fields = extract_structured_document(
        [page], uuid4(), processing_method="digital_text"
    )["fields"]

    assert fields["subtotal"]["normalized_value"] == "20.00"
    assert fields["tax_amount"]["normalized_value"] == "1.60"
    assert fields["tip_amount"]["normalized_value"] == "2.00"
    assert fields["total_amount"]["normalized_value"] == "23.60"
    assert fields["tax_amount"]["evidence"][0]["source_quote"] == "Tax: 1.60"
    assert fields["tip_amount"]["evidence"][0]["source_quote"] == "Tip: $2.00"


def test_extracted_values_keep_exact_page_and_text_evidence():
    document_id = uuid4()
    text = "Contoso Cafe\nReceipt\nTransaction Date: 2026-12-09\nCurrency: EUR\nTotal: €9.50"
    page = ProcessingPage(2, text, "ocr")
    fields = extract_structured_document(
        [page], document_id, processing_method="ocr"
    )["fields"]

    for field_name in ("merchant_name", "transaction_date", "currency", "total_amount"):
        evidence = fields[field_name]["evidence"][0]
        start, end = evidence["character_start"], evidence["character_end"]
        assert evidence["document_id"] == str(document_id)
        assert evidence["page_number"] == 2
        assert evidence["source_type"] == "ocr"
        assert evidence["source_quote"] == text[start:end]


def test_evidence_rejects_offsets_outside_page_text():
    page = ProcessingPage(1, "receipt", "digital_text")
    try:
        build_field_evidence(uuid4(), page, 0, 100)
    except ValueError as exc:
        assert "offsets" in str(exc)
    else:
        raise AssertionError("Invalid evidence offsets should be rejected.")
