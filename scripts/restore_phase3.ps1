param(
    [Parameter(Mandatory = $true)][string]$BackupDirectory,
    [string]$TargetDatabase = "ruletrace_restore_test",
    [string]$AdminUser = "postgres"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PgRestore = Get-Command pg_restore -ErrorAction SilentlyContinue
$Createdb = Get-Command createdb -ErrorAction SilentlyContinue
if (-not $PgRestore -or -not $Createdb) { throw "pg_restore and createdb must be available on PATH." }
if ($TargetDatabase -ne "ruletrace_restore_test") { throw "Restore is restricted to the explicitly isolated database ruletrace_restore_test." }

$Backup = (Resolve-Path -LiteralPath $BackupDirectory).Path
$ManifestPath = Join-Path $Backup "manifest.json"
$DumpPath = Join-Path $Backup "ruletrace.dump"
if (-not (Test-Path $ManifestPath) -or -not (Test-Path $DumpPath)) { throw "Backup manifest or database dump is missing." }
$Manifest = Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
if ($Manifest.database -ne "ruletrace") { throw "Backup manifest does not describe the RuleTrace development database." }

$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
try {
    $Exists = & psql -h 127.0.0.1 -U $AdminUser -d postgres -W -tA -c "SELECT 1 FROM pg_database WHERE datname = '$TargetDatabase'"
    if ($LASTEXITCODE -ne 0) { throw "Could not inspect restore target database." }
    if ($Exists.Trim() -eq "1") { throw "Restore target already exists; refusing to overwrite it." }
    if ((Read-Host "Create isolated restore database $TargetDatabase? Type Y") -cne "Y") { throw "Restore cancelled." }
    & $Createdb.Source -h 127.0.0.1 -U $AdminUser -W -O ruletrace_app $TargetDatabase
    if ($LASTEXITCODE -ne 0) { throw "Could not create isolated restore target." }
    & $PgRestore.Source --host 127.0.0.1 --username ruletrace_app --dbname $TargetDatabase --no-owner --no-acl --password $DumpPath
    if ($LASTEXITCODE -ne 0) { throw "pg_restore failed; the isolated target was not automatically dropped." }
} finally {
    Remove-Item Env:PGHOST, Env:PGPORT, Env:PGUSER -ErrorAction SilentlyContinue
}

if ($Manifest.uploads_included -and (Test-Path (Join-Path $Backup "uploads"))) {
    $RestoreFiles = Join-Path $Root "artifacts\restore-test\$([DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss'))\uploads"
    $null = New-Item -ItemType Directory -Path $RestoreFiles -Force
    & robocopy (Join-Path $Backup "uploads") $RestoreFiles /E /COPY:DAT /R:2 /W:2
    if ($LASTEXITCODE -gt 7) { throw "Restored files could not be copied to the isolated restore-test directory." }
    Write-Host "Files restored to isolated directory: $RestoreFiles"
}
Write-Host "Restore completed into $TargetDatabase."