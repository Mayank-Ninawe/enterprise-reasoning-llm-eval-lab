$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "RuleTrace Phase 3 preflight: $Root"
Write-Host "Python venv: $(Test-Path (Join-Path $Root '.venv\Scripts\python.exe'))"
Write-Host "Node: $(if (Get-Command node -ErrorAction SilentlyContinue) { node --version } else { 'not found' })"
Write-Host "npm: $(if (Get-Command npm -ErrorAction SilentlyContinue) { npm --version } else { 'not found' })"
Write-Host "psql: $(if (Get-Command psql -ErrorAction SilentlyContinue) { (Get-Command psql).Source } else { 'not found' })"
Write-Host "pg_dump: $(if (Get-Command pg_dump -ErrorAction SilentlyContinue) { (Get-Command pg_dump).Source } else { 'not found' })"
Get-Service -Name '*postgres*' -ErrorAction SilentlyContinue | Select-Object Name, Status
Write-Host "PostgreSQL localhost port: $(Test-NetConnection 127.0.0.1 -Port 5432 -InformationLevel Quiet -WarningAction SilentlyContinue)"
Write-Host "Local .env exists: $(Test-Path (Join-Path $Root '.env'))"
Write-Host "Upload directory exists: $(Test-Path (Join-Path $Root 'data\uploads'))"
git status --short