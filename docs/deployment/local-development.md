# Local Development (Windows PowerShell)

The local PostgreSQL environment is verified and available: PostgreSQL 19.0 is installed and the `postgresql-x64-19` Windows service is running, listening only on `127.0.0.1` and `::1` at port `5432`. `psql`, `pg_isready`, `pg_dump`, and `pg_restore` are available in the PostgreSQL bin directory. The `ruletrace` and `ruletrace_test` databases exist, the restricted `ruletrace_app` role is configured, and Alembic revision `33ba9183482c` is applied to `ruletrace`. PostgreSQL integration tests passed (2 tests); the earlier complete backend suite passed (50 tests). SQLite is used only for isolated tests/scratch migration verification, never as the application runtime. This is a local development status, not a production-readiness claim.

### Initial/pre-installation environment audit (historical)

At the initial audit, no `psql`/`pg_dump` was found; although a TCP listener may have existed on `127.0.0.1:5432`, PostgreSQL readiness was not confirmed. Database-backed local startup was then blocked until PostgreSQL was installed and configured. This describes the pre-installation state, not the current environment.

## Install/configure PostgreSQL

1. Install a supported PostgreSQL Windows distribution only from the official download page: `https://www.postgresql.org/download/windows/`. Include command-line tools. Keep the default local port `5432`; do not modify an unrelated cluster.
2. In an elevated PowerShell only if required by the installer, inspect the installed service: `Get-Service -Name '*postgres*'`. Start the exact stopped PostgreSQL service if your account has permission: `Start-Service -Name '<service name reported above>'`.
3. PostgreSQL tool discovery in `bootstrap_postgres.ps1` and `verify_phase3.ps1` checks, in order, an explicitly supplied binary directory, PATH, and the executable path of a running Windows service named `postgresql-*`. The scripts validate the complete set of tools they require (`psql.exe` and `createdb.exe` for bootstrap; `psql.exe` and `pg_isready.exe` for verification). If needed, set `POSTGRES_BIN_DIR` in the current PowerShell session or pass `-PostgresBinDirectory 'C:\Program Files\PostgreSQL\<version>\bin'`; neither method changes system PATH. An explicit directory must contain every required executable.
4. From `D:\RuleTrace`, run `powershell -ExecutionPolicy Bypass -File scripts\bootstrap_postgres.ps1`. To use a non-default administrator account, add `-AdminUser '<administrator>'`. The script prompts for the administrator password, creates `ruletrace_app` with LOGIN only if absent, and verifies that LOGIN is enabled. It creates `ruletrace` and `ruletrace_test` only when absent. Existing databases and their ownership and contents are preserved; the script never drops, recreates, or changes them. A pre-existing application role without LOGIN is reported as an error, not altered.
5. Set the role password without displaying it: connect with `psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -W`, then at `psql` run `\password ruletrace_app` and `\q`. Do not send the password to chat. Bootstrap never resets an existing role password.
6. Run `powershell -ExecutionPolicy Bypass -File scripts\configure_local_env.ps1`. It copies placeholders only and never overwrites an existing `.env`. Edit `D:\RuleTrace\.env` locally and replace the `CHANGE_ME` password in `DATABASE_URL`; URL-encode reserved characters in the password. Keep the workspace ID and local subject values as configured.
7. Verify service/client availability with `powershell -ExecutionPolicy Bypass -File scripts\phase3_preflight.ps1`. The migration script validates the PostgreSQL driver, exact loopback host, port, database, username, and a non-placeholder password before requesting confirmation; it never displays the password or full URL.

Use Windows PowerShell 5.1 or PowerShell 7. The bootstrap password prompts are interactive. `verify_phase3.ps1` reports PostgreSQL as available only when both required client tools are found and `pg_isready` confirms readiness at `127.0.0.1:5432`; a TCP listener alone is not readiness evidence.

## Start services

```powershell
Set-Location D:\RuleTrace
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
& .\.venv\Scripts\python.exe -m pip check
powershell -ExecutionPolicy Bypass -File scripts\migrate_database.ps1
& .\.venv\Scripts\python.exe backend\seed_demo_data.py
```

In separate PowerShell terminals:

```powershell
Set-Location D:\RuleTrace
powershell -ExecutionPolicy Bypass -File scripts\start_backend.ps1
```

```powershell
Set-Location D:\RuleTrace
powershell -ExecutionPolicy Bypass -File scripts\start_frontend.ps1
```

Backend listens only on `127.0.0.1:8000`; Vite uses `127.0.0.1:5173`. To opt into API mode, create `frontend\.env.local` from `frontend\.env.example`, keep `VITE_API_BASE_URL=http://127.0.0.1:8000`, and set `VITE_DATA_MODE=api`. Demo mode remains the default. API errors are displayed and never silently replaced with demo records.

## Verification

```powershell
Set-Location D:\RuleTrace
powershell -ExecutionPolicy Bypass -File scripts\run_backend_tests.ps1
powershell -ExecutionPolicy Bypass -File scripts\run_frontend_checks.ps1
powershell -ExecutionPolicy Bypass -File scripts\verify_phase3.ps1
```

The backend tests use isolated in-memory SQLite for API/unit coverage. They are not PostgreSQL integration evidence. `verify_phase3.ps1` performs offline checks and reports database availability; it does not migrate or modify databases. Run explicitly approved live migration/integration checks separately. Health checks: `http://127.0.0.1:8000/api/v1/health/live` and `/api/v1/health/ready`.

## Important limitations

No real authentication provider or malware scanning exists. Uploaded files remain `not_scanned` when no scanner is configured. Phase 4 queues supported document processing after upload; start the worker in a separate visible terminal with `powershell -ExecutionPolicy Bypass -File scripts\start_document_worker.ps1`. OCR model files may require a separately approved upstream download; model installation/inference details and Phase 4 tests are in [phase-4-local-setup.md](./phase-4-local-setup.md). This remains local development authentication, not production-ready malware protection. Do not bind the backend to `0.0.0.0`, expose it publicly, or submit sensitive enterprise documents. Verify D: BitLocker state with `Get-BitLockerVolume -MountPoint D:` before storing sensitive local data.