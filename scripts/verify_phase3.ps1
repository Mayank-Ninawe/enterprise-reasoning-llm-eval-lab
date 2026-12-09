param([string]$PostgresBinDirectory = $env:POSTGRES_BIN_DIR)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"

function Resolve-PostgresTools {
    param(
        [string]$ExplicitBinDirectory,
        [string[]]$RequiredExecutables
    )

    if (-not [string]::IsNullOrWhiteSpace($ExplicitBinDirectory)) {
        if (-not (Test-Path -LiteralPath $ExplicitBinDirectory -PathType Container)) {
            throw "PostgreSQL binary directory does not exist: $ExplicitBinDirectory"
        }
        $binDirectory = (Resolve-Path -LiteralPath $ExplicitBinDirectory).Path
        $missing = @($RequiredExecutables | Where-Object {
            -not (Test-Path -LiteralPath (Join-Path $binDirectory $_) -PathType Leaf)
        })
        if ($missing.Count -gt 0) {
            throw "PostgreSQL binary directory is missing required executable(s): $($missing -join ', ')."
        }

        $tools = @{}
        foreach ($executable in $RequiredExecutables) {
            $tools[$executable] = Join-Path $binDirectory $executable
        }
        return $tools
    }

    $directories = New-Object 'System.Collections.Generic.List[string]'
    $pathPsql = Get-Command -Name $RequiredExecutables[0] -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($pathPsql) {
        [void]$directories.Add((Split-Path -Parent $pathPsql.Source))
    }

    $services = @(Get-CimInstance -ClassName Win32_Service `
        -Filter "Name LIKE 'postgresql-%' AND State = 'Running'" `
        -ErrorAction SilentlyContinue)
    foreach ($service in $services) {
        $serviceMatch = [regex]::Match(
            [string]$service.PathName,
            '^\s*(?:"(?<path>[^"]+?\.exe)"|(?<path>.*?\.exe))(?=\s|$)',
            [System.Text.RegularExpressions.RegexOptions]::IgnoreCase
        )
        if ($serviceMatch.Success) {
            [void]$directories.Add((Split-Path -Parent $serviceMatch.Groups["path"].Value))
        }
    }

    $issues = New-Object 'System.Collections.Generic.List[string]'
    foreach ($binDirectory in $directories) {
        $missing = @($RequiredExecutables | Where-Object {
            -not (Test-Path -LiteralPath (Join-Path $binDirectory $_) -PathType Leaf)
        })
        if ($missing.Count -gt 0) {
            [void]$issues.Add("$binDirectory (missing $($missing -join ', '))")
            continue
        }

        $tools = @{}
        foreach ($executable in $RequiredExecutables) {
            $tools[$executable] = Join-Path $binDirectory $executable
        }
        return $tools
    }

    if ($issues.Count -gt 0) {
        throw "Could not find all required PostgreSQL tools. Checked: $($issues -join '; '). Set POSTGRES_BIN_DIR or -PostgresBinDirectory."
    }
    throw "Could not discover PostgreSQL tools. Set POSTGRES_BIN_DIR or -PostgresBinDirectory, add PostgreSQL bin to PATH, or ensure its postgresql-* service is running."
}

$dependencyStatus = "NOT RUN"
$lintStatus = "NOT RUN"
$testStatus = "NOT RUN"
$syntaxStatus = "NOT RUN"
$frontendStatus = "NOT RUN"
$postgresStatus = "BLOCKED"
$livePostgresStatus = "BLOCKED"

function Invoke-PythonCheck {
    param(
        [string]$Name,
        [string[]]$Arguments
    )

    Write-Host "`n=== $Name ==="
    try {
        $output = & $Python @Arguments 2>&1
        $exitCode = $LASTEXITCODE
        $output | ForEach-Object { Write-Host $_ }
    } catch {
        Write-Host "FAIL: $Name could not run: $($_.Exception.Message)"
        return "FAIL"
    }

    if ($exitCode -ne 0) {
        Write-Host "FAIL: $Name exited with code $exitCode."
        return "FAIL"
    }
    Write-Host "PASS: $Name."
    return "PASS"
}

$dependencyStatus = Invoke-PythonCheck "Python dependency check" @("-m", "pip", "check")
$lintStatus = Invoke-PythonCheck "Backend Python lint" @("-m", "ruff", "check", "backend")

Write-Host "`n=== Backend tests ==="
$hadTestDatabaseUrl = Test-Path Env:\RULETRACE_TEST_DATABASE_URL
$savedTestDatabaseUrl = $env:RULETRACE_TEST_DATABASE_URL
if ($hadTestDatabaseUrl) {
    Remove-Item Env:\RULETRACE_TEST_DATABASE_URL
}
try {
    $testStatus = Invoke-PythonCheck "Backend tests (PostgreSQL integration disabled)" @(
        "-m", "pytest", "backend\tests", "-q"
    )
} finally {
    if ($hadTestDatabaseUrl) {
        $env:RULETRACE_TEST_DATABASE_URL = $savedTestDatabaseUrl
    }
}
if ($testStatus -eq "PASS") {
    Write-Host "PostgreSQL-dependent tests may be skipped; skips are not live integration evidence."
}

Write-Host "`n=== PowerShell syntax validation ==="
$syntaxErrorsFound = $false
foreach ($scriptFile in Get-ChildItem -LiteralPath $PSScriptRoot -Filter "*.ps1" -File) {
    $tokens = $null
    $parseErrors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile(
        $scriptFile.FullName,
        [ref]$tokens,
        [ref]$parseErrors
    )
    foreach ($parseError in $parseErrors) {
        $syntaxErrorsFound = $true
        $extent = $parseError.Extent
        Write-Host ("ERROR: {0}:{1}:{2}: {3}" -f
            $scriptFile.Name,
            $extent.StartLineNumber,
            $extent.StartColumnNumber,
            $parseError.Message)
    }
}
if ($syntaxErrorsFound) {
    $syntaxStatus = "FAIL"
    Write-Host "FAIL: PowerShell syntax errors were found."
} else {
    $syntaxStatus = "PASS"
    Write-Host "PASS: all .ps1 files in scripts parsed without execution."
}

Write-Host "`n=== Frontend checks ==="
try {
    & (Join-Path $PSScriptRoot "run_frontend_checks.ps1")
    if ($LASTEXITCODE -ne 0) {
        throw "Frontend checks exited with code $LASTEXITCODE."
    }
    $frontendStatus = "PASS"
} catch {
    $frontendStatus = "FAIL"
    Write-Host "FAIL: Frontend checks failed: $($_.Exception.Message)"
}

Write-Host "`n=== PostgreSQL availability ==="
$postgresTools = $null
$toolDiscoveryError = $null
try {
    $postgresTools = Resolve-PostgresTools `
        -ExplicitBinDirectory $PostgresBinDirectory `
        -RequiredExecutables @("psql.exe", "pg_isready.exe")
} catch {
    $toolDiscoveryError = $_.Exception.Message
}
$psql = if ($postgresTools) { $postgresTools["psql.exe"] } else { $null }
$pgIsReady = if ($postgresTools) { $postgresTools["pg_isready.exe"] } else { $null }
$localServerReady = $false
$localPortListening = Test-NetConnection `
    -ComputerName 127.0.0.1 `
    -Port 5432 `
    -InformationLevel Quiet `
    -WarningAction SilentlyContinue `
    -ErrorAction SilentlyContinue

if ($pgIsReady) {
    try {
        $readyOutput = & $pgIsReady -q -h 127.0.0.1 -p 5432 2>&1
        $readyExitCode = $LASTEXITCODE
        $localServerReady = ($readyExitCode -eq 0)
    } catch {
        $localServerReady = $false
    }
}

if ($psql -and $pgIsReady -and $localServerReady) {
    $postgresStatus = "AVAILABLE"
    $livePostgresStatus = "NOT RUN - requires a separate explicit integration step"
    Write-Host "PostgreSQL client tools and the local PostgreSQL server are available."
    Write-Host "No migrations or database writes were attempted."
} else {
    $postgresStatus = "BLOCKED"
    $livePostgresStatus = "BLOCKED - PostgreSQL integration was not run"
    if ($toolDiscoveryError) {
        Write-Warning "PostgreSQL tools are unavailable: $toolDiscoveryError"
    }
    $listenerSummary = if ($localPortListening -and -not $pgIsReady) {
        "a local TCP listener was detected, but PostgreSQL readiness could not be checked"
    } elseif ($localPortListening -and -not $localServerReady) {
        "a local TCP listener was detected, but pg_isready did not confirm PostgreSQL readiness"
    } elseif ($localServerReady -and -not $psql) {
        "PostgreSQL readiness was confirmed, but the required psql client tool is unavailable"
    } elseif ($localServerReady) {
        "PostgreSQL readiness was confirmed, but the required client tools are unavailable"
    } else {
        "no ready PostgreSQL server was detected on 127.0.0.1:5432"
    }
    Write-Warning "PostgreSQL verification is blocked: psql.exe and pg_isready.exe plus a ready local server are required ($listenerSummary)."
}

Write-Host "`n=== Phase 3 verification summary ==="
Write-Host "Dependency check:             $dependencyStatus"
Write-Host "Backend lint:                 $lintStatus"
Write-Host "Backend tests:                $testStatus"
Write-Host "PowerShell syntax validation: $syntaxStatus"
Write-Host "Frontend checks:              $frontendStatus"
Write-Host "PostgreSQL availability:      $postgresStatus"
Write-Host "Live PostgreSQL integration:  $livePostgresStatus"
Write-Host "Offline checks do not establish PostgreSQL integration or production readiness."

if (
    $dependencyStatus -ne "PASS" -or
    $lintStatus -ne "PASS" -or
    $testStatus -ne "PASS" -or
    $syntaxStatus -ne "PASS" -or
    $frontendStatus -ne "PASS"
) {
    exit 1
}
exit 0