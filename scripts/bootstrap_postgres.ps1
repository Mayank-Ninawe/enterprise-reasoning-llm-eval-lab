param(
    [string]$AdminUser = "postgres",
    [string]$PostgresBinDirectory = $env:POSTGRES_BIN_DIR
)

$ErrorActionPreference = "Stop"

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

$postgresTools = Resolve-PostgresTools `
    -ExplicitBinDirectory $PostgresBinDirectory `
    -RequiredExecutables @("psql.exe", "createdb.exe")
$psql = $postgresTools["psql.exe"]
$createdb = $postgresTools["createdb.exe"]

Write-Host "Creating the least-privilege RuleTrace login if absent. PostgreSQL will prompt for the administrator password."
$roleSql = 'DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = ''ruletrace_app'') THEN CREATE ROLE ruletrace_app LOGIN; END IF; END $$;'
$roleOutput = & $psql -h 127.0.0.1 -p 5432 -U $AdminUser -d postgres -W -v ON_ERROR_STOP=1 -c $roleSql 2>&1
$roleExitCode = $LASTEXITCODE
if ($roleExitCode -ne 0) {
    throw "Could not create or inspect the application role (psql exit code $roleExitCode)."
}

$roleStatusSql = "SELECT CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ruletrace_app' AND rolcanlogin) THEN 1 ELSE 0 END"
$roleStatusOutput = & $psql -h 127.0.0.1 -p 5432 -U $AdminUser -d postgres -W -tA -v ON_ERROR_STOP=1 -c $roleStatusSql 2>&1
$roleStatusExitCode = $LASTEXITCODE
if ($roleStatusExitCode -ne 0) {
    throw "Could not verify the application role (psql exit code $roleStatusExitCode)."
}
$roleStatus = (@($roleStatusOutput) -join "").Trim()
if ($roleStatus -ne "1") {
    throw "The application role ruletrace_app does not exist with LOGIN enabled."
}
Write-Host "Application role exists and LOGIN is enabled."

foreach ($database in @("ruletrace", "ruletrace_test")) {
    $existsOutput = & $psql -h 127.0.0.1 -p 5432 -U $AdminUser -d postgres -W -tA -v ON_ERROR_STOP=1 `
        -c "SELECT 1 FROM pg_database WHERE datname = '$database'" 2>&1
    $existsExitCode = $LASTEXITCODE
    if ($existsExitCode -ne 0) {
        throw "Could not inspect database $database (psql exit code $existsExitCode)."
    }
    $existsText = (@($existsOutput) -join "").Trim()

    if ($existsText -eq "1") {
        Write-Host "Database $database already exists; preserved."
        continue
    }
    if ($existsText -ne "") {
        throw "Database inspection for $database returned an unexpected result."
    }

    $createOutput = & $createdb -h 127.0.0.1 -p 5432 -U $AdminUser -W -O ruletrace_app $database 2>&1
    $createExitCode = $LASTEXITCODE
    if ($createExitCode -ne 0) {
        throw "Could not create database $database (createdb exit code $createExitCode)."
    }
    Write-Host "Created database $database."
}

Write-Host "Set the role password without displaying it: connect with psql, run \password ruletrace_app, then \q."
