from decimal import Decimal

from backend.app.services.document_processing.normalization import (
    normalize_currency,
    normalize_text,
    parse_date,
    parse_decimal,
)


def test_normalization_preserves_unicode_and_normalizes_whitespace():
    assert normalize_text("  Cafe\u0301\t  Receipt  ") == "Café Receipt"


def test_date_and_currency_normalization_are_explicit():
    parsed, needs_review = parse_date("2026-12-09")
    assert parsed.isoformat() == "2026-12-09"
    assert not needs_review
    assert parse_date("03/04/2026") == (None, True)
    parsed, needs_review = parse_date("04/13/26")
    assert parsed.isoformat() == "2026-04-13"
    assert not needs_review
    assert parse_date("03/04/26") == (None, True)
    assert normalize_currency("USD") == "USD"
    assert normalize_currency("€") == "EUR"
    assert normalize_currency("£") == "GBP"
    assert normalize_currency("₹") == "INR"
    assert normalize_currency("$") is None


def test_decimal_normalization_uses_decimal_and_rejects_non_finite_values():
    assert parse_decimal("1,234.50") == Decimal("1234.50")
    assert parse_decimal("(12.5)") == Decimal("-12.50")
    assert parse_decimal("NaN") is None
