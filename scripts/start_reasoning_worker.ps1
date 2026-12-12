$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$envFile = Join-Path $root ".env"

if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) {
    throw "Missing $envFile. Configure the local backend environment first."
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Missing project Python executable: $python"
}

Set-Location -LiteralPath $root
& $python @("-m", "backend.reasoning_worker") $args
$exitCode = $LASTEXITCODE
exit $exitCode
