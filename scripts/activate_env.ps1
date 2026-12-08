$ProjectRoot = "D:\RuleTrace"

Set-Location $ProjectRoot

$cachePaths = @{
    PIP_CACHE_DIR = "$ProjectRoot\.cache\pip"
    NPM_CONFIG_CACHE = "$ProjectRoot\.cache\npm"
    HF_HOME = "$ProjectRoot\.cache\huggingface"
    TORCH_HOME = "$ProjectRoot\.cache\torch"
    TEMP = "$ProjectRoot\.cache\tmp"
    TMP = "$ProjectRoot\.cache\tmp"
}

foreach ($key in $cachePaths.Keys) {
    [Environment]::SetEnvironmentVariable(
        $key,
        $cachePaths[$key],
        "Process"
    )
}

$python = "$ProjectRoot\.venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "Python virtual environment not found."
}

& "$ProjectRoot\.venv\Scripts\Activate.ps1"

Write-Host ""
Write-Host "RULETRACE ENVIRONMENT ACTIVATED" -ForegroundColor Green
Write-Host "Project: $ProjectRoot"
Write-Host "Python: $python"
Write-Host "PIP Cache: $env:PIP_CACHE_DIR"
Write-Host "HF Cache: $env:HF_HOME"
Write-Host "NPM Cache: $env:NPM_CONFIG_CACHE"
