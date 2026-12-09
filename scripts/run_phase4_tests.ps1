param([switch]$RunOcrSmoke)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
Set-Location -LiteralPath $Root

if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Project Python executable is missing: $Python"
}

Write-Host "=== Dependency check ==="
& $Python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Python dependency check failed." }

Write-Host "`n=== Backend Ruff ==="
& $Python -m ruff check backend
if ($LASTEXITCODE -ne 0) { throw "Backend lint failed." }

Write-Host "`n=== Backend unit, API, and configured integration tests ==="
if ([string]::IsNullOrWhiteSpace($env:RULETRACE_TEST_DATABASE_URL)) {
    Write-Host "PostgreSQL integration tests will report skipped: RULETRACE_TEST_DATABASE_URL is not set."
} else {
    Write-Host "PostgreSQL integration tests are enabled and guarded to ruletrace_test by the test fixture."
}
& $Python -m pytest backend\tests -q
if ($LASTEXITCODE -ne 0) { throw "Backend tests failed." }

if ($RunOcrSmoke -or $env:RULETRACE_RUN_OCR_SMOKE -eq "1") {
    Write-Host "`n=== Actual local OCR inference on a synthetic image ==="
    & $Python scripts\test_ocr_engine.py
    if ($LASTEXITCODE -ne 0) { throw "OCR smoke test failed." }
} else {
    Write-Host "`nOCR smoke test skipped. Use -RunOcrSmoke after approving/obtaining the local model files."
}
