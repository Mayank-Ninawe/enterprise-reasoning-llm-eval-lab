from backend.app.services.document_processing.validation import validate_extraction


def test_validation_flags_total_mismatch_and_negative_values():
    extraction = {
        "fields": {
            "subtotal": {"status": "extracted", "normalized_value": "10.00", "value": "10", "evidence": [{}]},
            "tax_amount": {"status": "extracted", "normalized_value": "1.00", "value": "1", "evidence": [{}]},
            "tip_amount": {"status": "extracted", "normalized_value": "-2.00", "value": "-2", "evidence": [{}]},
            "total_amount": {"status": "extracted", "normalized_value": "10.00", "value": "10", "evidence": [{}]},
        }
    }

    codes = {item["code"] for item in validate_extraction(extraction)}

    assert codes == {"negative_amount", "total_does_not_reconcile"}
