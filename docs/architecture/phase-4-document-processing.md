# Phase 4: Document processing architecture

## Status and scope

Phase 4 adds a local, asynchronous document-processing foundation to the existing RuleTrace upload and workspace architecture. It extracts document text and deterministic evidence-backed fields only; it does not retrieve policies, run model reasoning, or decide reimbursement outcomes. OCR results and extraction scores are not calibrated accuracy.

## Upload-to-extraction sequence

1. The existing document API validates the name, extension, size, content signature, case ownership, and configured malware-scanner result.
2. The original bytes are finalized in private local storage. The existing `documents` row and a `queued` `document_processing_jobs` row are committed in the same database transaction. Upload completion is not processing completion.
3. `backend.worker` claims one eligible job inside a transaction with `SELECT ... FOR UPDATE SKIP LOCKED`, increments the attempt, and gives it a lease.
4. The worker verifies the stored file checksum and dispatches by the validated extension.
5. PDF pages use native text first; pages that fail the documented quality threshold are rendered and sent to the local OCR adapter. Images use local OCR. CSV/XLS/XLSX are read as structured rows, never passed to OCR.
6. Page/sheet text, processing metadata, structured extraction, evidence offsets, and validation results are saved together. A worker token check prevents a stale lease holder from overwriting a newer attempt.
7. Workspace-scoped status and extraction endpoints expose the derived results. The frontend polls only non-terminal jobs and stops when the job finishes. Case detail labels OCR processing and malware-scan status separately; processing never changes the scan result.

## Services and persistence

- `backend/app/services/document_processing/dispatcher.py`: ownership-aware storage lookup, checksum verification, format dispatch, extraction orchestration.
- `pdf_processor.py`, `image_processor.py`, and `spreadsheet_processor.py`: bounded source-specific processing.
- `ocr/base.py` and `ocr/rapidocr.py`: provider-neutral adapter and lazy, thread-safe RapidOCR integration.
- `normalization.py`, `extractor.py`, and `validation.py`: deterministic normalization, field candidates, evidence offsets, and validation.
- `backend/app/repositories/document_processing_repository.py`: idempotent enqueue, lease claim/recovery, result save, and retry transitions.
- `backend/app/services/document_processing/worker.py` and `backend/worker.py`: worker lifecycle and executable CLI.
- `document_processing_jobs`, `document_pages`, and `document_extractions`: durable queue and derived-result storage. Original documents remain separate and immutable.

Job states are `queued`, `processing`, `retry_wait`, `succeeded`, `partial`, and `failed`. Retryable OCR failures use exponential delay, capped at one hour, up to the configured attempt limit (default 3). Invalid/unsupported documents and unavailable OCR dependencies do not retry automatically. An expired lease is reclaimed by the next worker poll. A failed job is retried only after an explicit retry request. A completed job is reprocessed only after an explicit `reprocess: true` request; previous extraction rows remain intact.

The database has a partial unique index for active jobs per workspace/document. PostgreSQL row claiming and recovery must be verified by the dedicated PostgreSQL integration test; SQLite test fixtures do not prove `SKIP LOCKED` semantics.

## PDF OCR decision

`should_run_ocr` reports a reason for each page. Defaults are configurable:

- Keep native text when it has at least 30 non-whitespace characters, 4 words, and a 0.60 alphanumeric ratio.
- Otherwise use OCR when the page is blank/sparse or detected image coverage is at least 0.65.
- Native text is not OCRed merely because the page also contains an image.
- OCR renders at 180 DPI by default; page count defaults to a maximum of 100.

These are operational starting points, not universally optimal thresholds. Native text and OCR text are stored separately per page with the method and engine metadata.

## Spreadsheet provenance

CSV uses UTF-8-with-optional-BOM and retains original row and cell values. XLSX uses read-only `openpyxl` with formulas disabled for value extraction; a formula with no cached result remains unavailable and is flagged. XLS uses read-only `xlrd`; macros are not executed. Worksheet names and row/cell references are preserved in page metadata and API evidence where a field can be linked to a cell.

## Extraction and provenance

The versioned schema is documented in [phase-4-extraction-schema.md](./phase-4-extraction-schema.md). A populated field is tied to a document ID, page, exact source quote, and character offsets; spreadsheet references also carry sheet/row/cell identity. An unsupported or ungrounded value must not be presented as extracted.

`confidence_type: heuristic` describes a deterministic extraction rule score, not probability of correctness (current fixed values are 0.75 for field matches and 0.55 for document type). Ambiguous dates use `needs_review`. Different candidate values use `conflicting`. OCR engine scores are stored separately per OCR line and evidence; low OCR scores flag associated fields for review. Merchant extraction accepts explicit merchant/supplier/vendor labels or a business-name line immediately before a receipt/invoice heading. Dates remain tied to transaction, invoice, or due-date labels; a standalone `Date` is treated as a transaction date only for a recognized receipt. Currency codes and unambiguous EUR/GBP/INR symbols are supported, while `$` is not used to guess a currency.

## Failure handling and extension points

API responses include safe error codes/messages, never paths or stack traces. The worker logs job IDs, safe codes, and exception types, not document text. Adapters keep OCR replaceable; the deterministic extractor can be replaced independently. The default stack is local RapidOCR/ONNX Runtime CPU and never sends uploaded documents to a cloud OCR provider.

RapidOCR models are lazily initialized. If model files are not already cached, its first real inference may require a separate model download; do not treat package installation or engine construction as proof that inference works. Use `scripts/test_ocr_engine.py` with the synthetic image after model files are approved and available.

## Current limitations

- OCR model files and a real inference smoke test are environment-dependent; model download is not implicit in normal verification.
- Deterministic field extraction supports labeled merchant, document number, date, currency, subtotal, tax, tip, and total candidates plus a constrained merchant-header pattern. It does not infer a merchant from a claim, filename, logo, or external data, or infer line items from free-form receipt layouts; line items currently remain empty.
- OCR execution has input/page/pixel/text bounds and worker leases, but no forcibly cancellable per-page ONNX timeout.
- PDF language detection, image rotation detection beyond EXIF orientation, spreadsheet formulas with missing cached values, and antivirus scanning are not provided.
- Workspace auth remains the existing local development identity and is not production authentication.
- PostgreSQL live migration, row-locking integration, and actual OCR inference must be run separately where configured.
