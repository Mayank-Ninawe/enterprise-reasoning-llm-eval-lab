$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Project virtual environment is missing." }
if (-not (Test-Path (Join-Path $Root ".env"))) { throw "Create .env and configure PostgreSQL first." }
& $Python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000