$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$envFile = Join-Path $root ".env"

$once = $false
$pollInterval = $null
$maxJobs = $null
$index = 0
while ($index -lt $args.Count) {
    $argument = [string]$args[$index]
    switch -Regex ($argument) {
        '^(--once|-Once)$' {
            $once = $true
            break
        }
        '^(--poll-interval|-PollInterval)$' {
            $index++
            if ($index -ge $args.Count) {
                throw "Missing value for $argument."
            }
            $pollInterval = [double]::NaN
            if (-not [double]::TryParse(
                [string]$args[$index],
                [System.Globalization.NumberStyles]::Float,
                [System.Globalization.CultureInfo]::InvariantCulture,
                [ref]$pollInterval
            ) -or $pollInterval -le 0) {
                throw "Poll interval must be a positive number."
            }
            break
        }
        '^(--max-jobs|-MaxJobs)$' {
            $index++
            if ($index -ge $args.Count) {
                throw "Missing value for $argument."
            }
            $maxJobs = 0
            if (-not [int]::TryParse([string]$args[$index], [ref]$maxJobs) -or $maxJobs -le 0) {
                throw "Maximum jobs must be a positive integer."
            }
            break
        }
        default {
            throw "Unsupported worker argument '$argument'. Use -Once, -PollInterval <seconds>, or -MaxJobs <count>."
        }
    }
    $index++
}

if ($once -and $null -ne $maxJobs) {
    throw "Choose -Once or -MaxJobs, not both."
}
if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) {
    throw "Missing $envFile. Configure the local backend environment first."
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Missing project Python executable: $python"
}

$pythonVersion = & $python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
if ($LASTEXITCODE -ne 0 -or $pythonVersion -ne "3.13") {
    throw "Expected the existing Python 3.13 environment, found '$pythonVersion'."
}

$pythonArguments = @("-m", "backend.worker")
if ($once) {
    $pythonArguments += "--once"
    Write-Host "Starting document worker in one-job mode."
} elseif ($null -ne $maxJobs) {
    $pythonArguments += @("--max-jobs", [string]$maxJobs)
    Write-Host "Starting document worker with a maximum of $maxJobs jobs."
} else {
    Write-Host "Starting document worker in continuous mode. Press Ctrl+C to stop."
}
if ($null -ne $pollInterval) {
    $pythonArguments += @("--poll-interval", $pollInterval.ToString(
        [System.Globalization.CultureInfo]::InvariantCulture
    ))
}

Set-Location -LiteralPath $root
& $python @pythonArguments
$workerExitCode = $LASTEXITCODE
if ($workerExitCode -eq 0) {
    Write-Host "Document worker exited successfully."
} else {
    Write-Error "Document worker exited with code $workerExitCode."
}
exit $workerExitCode
