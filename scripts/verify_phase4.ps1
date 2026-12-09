$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
Set-Location -LiteralPath $Root

function Invoke-Check {
    param([string]$Name, [scriptblock]$Action)
    Write-Host "`n=== $Name ==="
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE."
    }
}

if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Project Python executable is missing: $Python"
}

Invoke-Check "Python dependencies" { & $Python -m pip check }
Invoke-Check "Backend Ruff" { & $Python -m ruff check backend }

$hadTestDatabaseUrl = Test-Path Env:\RULETRACE_TEST_DATABASE_URL
$savedTestDatabaseUrl = $env:RULETRACE_TEST_DATABASE_URL
if ($hadTestDatabaseUrl) { Remove-Item Env:\RULETRACE_TEST_DATABASE_URL }
try {
    Invoke-Check "Backend unit/API tests (live PostgreSQL disabled)" {
        & $Python -m pytest backend\tests --ignore=backend\tests\integration -q
    }
} finally {
    if ($hadTestDatabaseUrl) { $env:RULETRACE_TEST_DATABASE_URL = $savedTestDatabaseUrl }
}

Push-Location (Join-Path $Root "frontend")
try {
    Invoke-Check "Frontend lint" { npm run lint }
    Invoke-Check "Frontend production build" { npm run build }
} finally {
    Pop-Location
}

Write-Host "`n=== PowerShell syntax ==="
$syntaxFailed = $false
foreach ($file in Get-ChildItem -LiteralPath $PSScriptRoot -Filter "*.ps1" -File) {
    $tokens = $null
    $parseErrors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile(
        $file.FullName, [ref]$tokens, [ref]$parseErrors
    )
    if ($parseErrors.Count -gt 0) {
        $syntaxFailed = $true
        $parseErrors | ForEach-Object { Write-Error "$($file.Name): $($_.Message)" }
    }
}
if ($syntaxFailed) { throw "PowerShell syntax check failed." }
Write-Host "All scripts parsed successfully; no script was executed by this syntax check."

Write-Host "`n=== OCR dependency/model readiness ==="
& $Python -c "from importlib.metadata import version; from rapidocr import RapidOCR; engine=RapidOCR(); print('RapidOCR', version('rapidocr'), 'CPU ONNX package', version('onnxruntime'), 'engine constructed; inference is lazy')"
if ($LASTEXITCODE -ne 0) { throw "OCR package initialization check failed." }
Write-Host "Actual inference/model availability is not asserted here. Run scripts\test_ocr_engine.py explicitly."

Write-Host "`n=== PostgreSQL readiness and current Alembic revision (read only) ==="
& $Python -c "from backend.app.core.config import get_settings; from sqlalchemy import create_engine, text; engine=create_engine(get_settings().database_url.get_secret_value()); connection=engine.connect(); connection.execute(text('select 1')); connection.close(); engine.dispose(); print('PostgreSQL connection ready')"
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL readiness check failed. No migration was applied." }
& $Python -m alembic -c alembic.ini current
if ($LASTEXITCODE -ne 0) { throw "Could not read the current migration revision. No migration was applied." }
Write-Host "Verification completed without applying migrations or writing to PostgreSQL."
