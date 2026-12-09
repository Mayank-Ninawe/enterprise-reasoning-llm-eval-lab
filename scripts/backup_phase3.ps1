param([string]$DatabaseName = "ruletrace")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PgDump = Get-Command pg_dump -ErrorAction SilentlyContinue
if (-not $PgDump) { throw "pg_dump was not found on PATH." }
if ($DatabaseName -ne "ruletrace") { throw "Only the configured local development database can be backed up by this helper." }

$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$BackupDirectory = Join-Path $Root "artifacts\backups\$Timestamp"
$null = New-Item -ItemType Directory -Path $BackupDirectory -Force
$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
$env:PGUSER = "ruletrace_app"
$env:PGDATABASE = $DatabaseName
try {
    & $PgDump.Source --format=custom --no-owner --file (Join-Path $BackupDirectory "ruletrace.dump") --password
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed." }
} finally {
    Remove-Item Env:PGHOST, Env:PGPORT, Env:PGUSER, Env:PGDATABASE -ErrorAction SilentlyContinue
}

$UploadSource = Join-Path $Root "data\uploads"
$UploadTarget = Join-Path $BackupDirectory "uploads"
if (Test-Path $UploadSource) {
    $null = New-Item -ItemType Directory -Path $UploadTarget -Force
    & robocopy $UploadSource $UploadTarget /E /COPY:DAT /R:2 /W:2
    if ($LASTEXITCODE -gt 7) { throw "Upload directory copy failed with robocopy exit code $LASTEXITCODE." }
}
$Manifest = [ordered]@{
    created_at_utc = [DateTime]::UtcNow.ToString("o")
    database = $DatabaseName
    dump_file = "ruletrace.dump"
    uploads_included = (Test-Path $UploadSource)
}
$Manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $BackupDirectory "manifest.json") -Encoding UTF8
Write-Host "Backup completed: $BackupDirectory"