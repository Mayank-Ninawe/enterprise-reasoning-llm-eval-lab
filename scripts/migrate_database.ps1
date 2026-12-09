$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path (Join-Path $Root ".env"))) { throw "Create .env first with scripts\configure_local_env.ps1 and set DATABASE_URL." }

$ValidationCode = "from backend.app.core.config import get_settings; from backend.app.core.migration_safety import validate_migration_target; target = validate_migration_target(get_settings().database_url.get_secret_value()); print(f'Validated migration target: driver={target.driver}, host={target.host}, port={target.port}, database={target.database}, username={target.username}')"
& $Python -c $ValidationCode
if ($LASTEXITCODE -ne 0) { throw "Refusing migration; database target validation failed. Alembic was not run." }

if ((Read-Host "Apply reviewed Alembic upgrades to this local development database? Type Y") -cne "Y") { throw "Migration cancelled." }
& $Python -m alembic -c alembic.ini upgrade head
$AlembicExitCode = $LASTEXITCODE
if ($AlembicExitCode -ne 0) { throw "Alembic upgrade failed with exit code $AlembicExitCode." }