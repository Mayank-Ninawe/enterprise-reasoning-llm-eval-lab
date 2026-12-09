$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Target = Join-Path $Root ".env"
$Example = Join-Path $Root ".env.example"

if (Test-Path $Target) {
    Write-Host "Existing .env preserved; no files changed."
    exit 0
}
if (-not (Test-Path $Example)) { throw "Missing .env.example." }
Copy-Item -LiteralPath $Example -Destination $Target
Write-Host "Created ignored .env from placeholders. Set DATABASE_URL locally; do not share its password."