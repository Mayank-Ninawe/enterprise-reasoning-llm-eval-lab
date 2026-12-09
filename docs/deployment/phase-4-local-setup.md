# Phase 4 local setup (Windows)

Phase 4 uses the repository's existing `D:\RuleTrace\.venv` and local PostgreSQL. It does not require Docker, a paid API, CUDA, or a cloud OCR provider.

## Dependencies and model files

The selected packages have compatible Windows/Python 3.13 wheels. Direct package versions are listed in `backend/requirements.txt`; run:

```powershell
Set-Location D:\RuleTrace
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
& .\.venv\Scripts\python.exe -m pip check
```

RapidOCR initialization is lazy. Installing `rapidocr` and `onnxruntime` does not prove that the local models are present. The first inference may fetch model files from the upstream model host. Uploaded documents are not sent to that host; only the OCR model is downloaded. Obtain user approval for a model download/network operation before running the inference smoke test. Keep any approved model cache outside Git.

## Migration and worker startup

Review the new revision `c51a7d9042ef` before applying it. The main `ruletrace` migration remains a user-approved manual operation:

```powershell
Set-Location D:\RuleTrace
powershell -ExecutionPolicy Bypass -File scripts\migrate_database.ps1
```

Do not run the migration against `ruletrace_test` manually unless the PostgreSQL integration-test fixture is intentionally configured; the fixture verifies that its URL names exactly `ruletrace_test`.

In a separate visible PowerShell terminal, start the queue worker in the foreground:

```powershell
Set-Location D:\RuleTrace
powershell -ExecutionPolicy Bypass -File scripts\start_document_worker.ps1
```

Use `-Once` or `-MaxJobs 5` after the script name to process a bounded number of jobs, for example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_document_worker.ps1 --once
```

The worker requires `.env`, uses `.venv\Scripts\python.exe`, and does not create a hidden process.

## Synthetic samples and validation

Generate synthetic local sample files (the directory is Git-ignored):

```powershell
Set-Location D:\RuleTrace
& .\.venv\Scripts\python.exe scripts\generate_phase4_samples.py
```

Run unit/API tests and any explicitly configured PostgreSQL integration tests:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_phase4_tests.ps1
```

After model files are approved and available, run actual inference on a generated synthetic receipt:

```powershell
& .\.venv\Scripts\python.exe scripts\test_ocr_engine.py
```

This prints only synthetic OCR output and exits non-zero unless the expected text is recognized. `scripts\verify_phase4.ps1` checks dependencies, lint, unit/API tests, frontend lint/build, PowerShell syntax, PostgreSQL readiness, and current Alembic revision. It reads but never applies migrations. It checks lazy OCR construction only; run the explicit smoke test for model/inference evidence.

## Limits and troubleshooting

Defaults include the existing 15 MB upload limit, 100 PDF pages, 1,000,000 extracted characters, 20 million image pixels, 10,000 rows, 128 columns, and 180 DPI rendering. Settings are available as `DOCUMENT_PROCESSING_*` environment values; lower limits may be appropriate on constrained machines.

- If the first smoke test reports missing model files, obtain approval for the upstream model download and retry. Do not copy model files from untrusted sources.
- If PostgreSQL integration tests skip, set `RULETRACE_TEST_DATABASE_URL` only to the dedicated `ruletrace_test` database. The test fixture refuses other databases.
- If `verify_phase4.ps1` reports a PostgreSQL connection or migration status failure, check the existing local PostgreSQL service and `.env` locally; do not paste database credentials into chat.
- A worker marks unsupported/corrupt/encrypted documents failed without retry. A transient OCR engine failure is retried within the configured maximum.
- Antivirus remains `not_scanned` when no scanner is configured. This setup is a local development system, not production authentication or malware protection.
