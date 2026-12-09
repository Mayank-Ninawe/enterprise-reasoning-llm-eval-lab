from decimal import Decimal, InvalidOperation


def validate_extraction(extraction: dict) -> list[dict]:
    results: list[dict] = []
    fields = extraction.get("fields", {})

    for name in ("subtotal", "tax_amount", "tip_amount", "total_amount"):
        field = fields.get(name, {})
        normalized = field.get("normalized_value")
        if field.get("status") != "extracted" or normalized is None:
            continue
        try:
            value = Decimal(str(normalized))
        except InvalidOperation:
            results.append({"code": "invalid_amount", "field": name, "status": "invalid"})
            continue
        if not value.is_finite():
            results.append({"code": "invalid_amount", "field": name, "status": "invalid"})
        elif value < 0:
            results.append({"code": "negative_amount", "field": name, "status": "needs_review"})

    parts = [fields.get(name, {}) for name in ("subtotal", "tax_amount", "tip_amount")]
    total = fields.get("total_amount", {})
    if total.get("status") == "extracted" and all(item.get("status") == "extracted" for item in parts):
        try:
            expected = sum(Decimal(str(item["normalized_value"])) for item in parts)
            actual = Decimal(str(total["normalized_value"]))
        except (InvalidOperation, KeyError):
            pass
        else:
            if expected != actual:
                results.append(
                    {
                        "code": "total_does_not_reconcile",
                        "field": "total_amount",
                        "status": "needs_review",
                    }
                )

    for name, field in fields.items():
        if field.get("status") in {"conflicting", "needs_review", "invalid"}:
            results.append(
                {
                    "code": f"field_{field['status']}",
                    "field": name,
                    "status": "invalid" if field["status"] == "invalid" else "needs_review",
                }
            )
        if field.get("value") is not None and not field.get("evidence"):
            field["status"] = "needs_review"
            field["confidence_score"] = None
            field["confidence_type"] = None
            results.append({"code": "missing_evidence", "field": name, "status": "needs_review"})
    return results
