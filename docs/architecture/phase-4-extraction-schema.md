# Phase 4 extraction schema

The API returns schema version `1.0`. Missing values remain `null`; every populated value must have evidence from stored source text. Normalized values are separate from the source value.

| Field | Value / normalization | Evidence and status notes |
|---|---|---|
| `document_type` | `invoice`, `receipt`, or null | Grounded keyword evidence; a heuristic classification, not a document classifier. |
| `document_language` | null in this implementation | No language detection is currently performed. |
| `page_count` | Integer count of persisted pages/sheets | Processing metadata, not a receipt field. |
| `processing_method` | `digital_text`, `ocr`, `spreadsheet`, `mixed`, or `unknown` | Actual method used by the dispatcher. |
| `merchant_name` | Labeled merchant/vendor/supplier source string, or a business-name line immediately before a `Receipt` or `Invoice` heading | Not inferred from claims, filenames, logos, or external data. |
| `supplier_name` | null unless independently identified | No separate supplier heuristic is currently enabled. |
| `invoice_number` | Labeled invoice number/no/# source string | No generated identifiers. |
| `receipt_number` | Labeled receipt number/no/# source string | No generated identifiers. |
| `transaction_date` | ISO `YYYY-MM-DD` from a transaction/purchase-date label, or a standalone date label on a recognized receipt, when unambiguous | Invoice-date and due-date labels are handled only by their respective fields. Ambiguous slash/hyphen dates are `needs_review`; no current date is substituted. Two-digit years follow Python's standard `%y` year window. |
| `invoice_date` | ISO date from an invoice-date label | Same ambiguity handling as transaction date. |
| `due_date` | ISO date from a due-date label | No inference. |
| `subtotal`, `tax_amount`, `tip_amount`, `total_amount` | Decimal rendered with two fractional digits | Decimal arithmetic; labeled source amounts only. Reconciliation warns but never corrects values. |
| `currency` | Explicit supported three-letter currency code or unambiguous `€`, `£`, and `₹` symbols | `$` and `¥` remain unresolved because each can refer to multiple currencies. No locale/default currency is assumed. |
| `line_items` | Empty list until layout-specific evidence can be safely extracted | No line-item values are synthesized. |

Each field contains:

```json
{
  "value": "source value",
  "normalized_value": "normalized value",
  "status": "extracted",
  "confidence_score": 0.75,
  "confidence_type": "heuristic",
  "evidence": []
}
```

`status` is `extracted`, `not_found`, `needs_review`, `conflicting`, or `invalid`. For conflict, the candidate values and evidence for each are retained; the normalized value is null. A `needs_review` date retains its source candidate and evidence but has no normalized date.

The `confidence_score` is a deterministic, rule-based indicator from 0 to 1, not a calibrated probability or accuracy estimate. Field matches currently use 0.75; keyword document-type classification uses 0.55; ambiguous-date review uses 0.35. OCR confidence is a distinct engine measurement stored on source evidence and never substituted for heuristic confidence.

Evidence includes `document_id`, one-based `page_number`, `source_type`, exact `source_quote`, valid character offsets when available, and optional OCR bounding box/confidence. Spreadsheet evidence additionally includes sheet, row, column, and cell reference where derivable. `source_quote` must equal the corresponding substring of the persisted page text. Evidence that cannot satisfy this invariant must not be represented as an extracted field.
