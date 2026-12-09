$ErrorActionPreference = "Stop"
$Frontend = Join-Path (Split-Path -Parent $PSScriptRoot) "frontend"
Set-Location $Frontend
npm run lint
if ($LASTEXITCODE -ne 0) { throw "Frontend lint failed." }
npm run build
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }