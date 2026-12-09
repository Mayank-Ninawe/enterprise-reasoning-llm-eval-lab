# Phase 4 document-processing security

## Input and storage boundaries

Processing starts only after the existing upload flow verifies extension/signature, size, case/policy ownership, storage state, and scanner status. The original is retained in the private local storage backend and is never rewritten by normalization or OCR. The worker resolves storage keys through the existing containment/symlink checks and compares the stored bytes against the recorded SHA-256 before processing. Derived page text and extraction records are separate database rows and remain workspace scoped.

Limits include the existing 15 MB upload cap; PDF page count and total text limits; image pixel count; spreadsheet row/column and extracted-text caps; and XLSX archive entry/expanded-size/compression checks. XLSX workbooks are opened read-only and formulas are not calculated. XLS formulas/macros are not executed. PDF JavaScript and embedded content are not run. No extracted payment-card number, CVV, bank credential, or other payment instrument schema is provided.

## Privacy and logs

OCR runs locally through RapidOCR and ONNX Runtime CPU. Uploaded document bytes/text are not submitted to an external OCR API. RapidOCR may need to download upstream model binaries on first inference; this is a model-only download, not document transfer, and requires separate operator approval. The worker logs identifiers, safe error codes, and exception types, not extracted text, filenames, file paths, or database URLs.

Processing/extraction endpoints use the existing permission checks and workspace-scoped queries. The worker is an internal local service, not an HTTP endpoint. API errors do not return stack traces or physical storage paths. Development authentication remains local demo authentication and is not a production security boundary.

## Risk and limitations

The existing scanner is unconfigured and returns `not_scanned`; this phase does not claim antivirus or malware detection. Resource bounds and leases reduce accidental load but do not forcibly interrupt a hung OCR inference. OCR and deterministic field extraction can be wrong; ambiguous/conflicting fields are flagged and require human review. Confidence values are uncalibrated heuristic indicators. Original files, extracted text, and financial metadata remain sensitive local data and should only be used with synthetic or approved test documents.
