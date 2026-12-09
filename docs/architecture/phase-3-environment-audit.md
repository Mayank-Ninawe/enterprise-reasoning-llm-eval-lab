# Phase 3 Environment Audit

Audit date: 2026-12-09
Project root: `D:\RuleTrace`

## Verified environment

- OS and shell: Windows; the integrated terminal is `cmd`. PowerShell 5.1 is available and was used for Windows-specific inventory.
- Python: 3.13.7, running from `D:\RuleTrace\.venv\Scripts\python.exe`.
- pip: 25.2 from `D:\RuleTrace\.venv\Lib\site-packages\pip`.
- `pip check`: passed with `No broken requirements found.`
- Node.js: v22.14.0.
- npm: 10.9.2.
- D: drive: 60.1 GiB free at audit time.
- `Get-BitLockerVolume` is available. The D: volume encryption state was not queried during this audit and remains unverified.

## Installed Python packages

Versions reported by `.venv` at audit time:

```text
annotated-doc==0.0.7
annotated-types==0.8.0
anyio==4.16.0
certifi==2026.11.20
click==8.5.1
colorama==0.4.6
fastapi==0.165.2
h11==0.16.0
httpcore==1.0.9
httpx==0.29.0
idna==3.21
iniconfig==2.3.1
opentelemetry-api==1.46.1
packaging==26.4
pip==25.2
pluggy==1.7.0
pydantic==2.14.4
pydantic_core==2.50.5
pydantic-settings==2.16.4
Pygments==2.21.0
pytest==9.2.0
python-dotenv==1.2.4
python-multipart==0.0.34
PyYAML==6.0.4
ruff==0.17.6
starlette==1.10.0
typing_extensions==4.16.0
typing-inspection==0.4.5
uvicorn==0.56.0
watchfiles==1.3.0
websockets==17.4
```

SQLAlchemy, Alembic, and Psycopg were not present in the audited environment.

## Frontend environment

The installed top-level dependencies are React 19.3.1, React DOM 19.3.1, React Router 7.18.7, Vite 8.4.2, TypeScript 6.0.3, Three.js 0.187.0, Motion 15.0.2, and lucide-react 1.89.0. ESLint 10.16.0 and the configured TypeScript/React ESLint plugins are installed.

Baseline commands from `D:\RuleTrace\frontend`:

- `npm ls --depth=0`: passed; all declared top-level dependencies were present.
- `npm run lint`: passed.
- `npm run build`: passed. Vite emitted its existing large-chunk advisory for the 3D constellation bundle.

## Git and repository state

- Branch: `main`.
- HEAD: `b98c22a` (`feat: complete RuleTrace enterprise frontend and optimize loading`).
- Tracked working-tree changes: none observed before Phase 3 edits.
- Existing untracked files, preserved: `scripts/fix_reasoning_trace_lint.py`, `scripts/refine_dashboard_ui.ps1`, and `scripts/refine_dashboard_ui.py`.
- `.gitattributes` enforces LF for source/docs and CRLF for PowerShell scripts.
- `.gitignore` already ignores `.env`, `.env.*` while allowing `.env.example`, Python/Node build artifacts, and `data/uploads/`.

## Existing application

- Backend: `backend/app/main.py` defines `GET /` and `GET /api/v1/health`, plus explicit localhost Vite CORS origins. There is no existing database, model, migration, repository, or storage layer.
- Backend tests: `backend/tests/test_health.py` contains root and health endpoint checks. Baseline `python -m pytest backend/tests -q`: 2 passed, 1 upstream Starlette/httpx deprecation warning.
- Frontend: Vite/React app with lazy route pages, a React context provider, localStorage-backed demo cases/policies/settings, and existing demo datasets. The New Analysis wizard stages files in browser memory and creates demonstration records locally. Cases, case details, overview, and policy views currently consume demo context; no centralized API client was found in the inspected app files.
- Existing scripts: `scripts/activate_env.ps1`, `scripts/fix_reasoning_trace_lint.py`, `scripts/refine_dashboard_ui.ps1`, and `scripts/refine_dashboard_ui.py`. The three untracked utility scripts were preserved; none will be overwritten.
- Data storage: `data/uploads/` did not exist at audit time. The existing ignore rule covers it.
- Secrets: `.env` presence was not confirmed during the initial inventory; `.env` and `.env.*` are ignored by Git.

## PostgreSQL and storage prerequisites

- `psql` and `pg_dump`: not found on PATH.
- PostgreSQL Windows service: no matching service was reported.
- `127.0.0.1:5432`: connection failed.
- PostgreSQL server/client version, roles, databases, and successful database connectivity: not available for verification.
- The project venv currently lacks the SQLAlchemy/Alembic/Psycopg runtime packages.
- Local storage directory is absent; the implementation may create it as a non-destructive application prerequisite.

## Actions and baseline evidence

- Read-only repository, dependency, service, port, drive, backend, and frontend inventory completed.
- No packages were installed and no existing source files were changed before this report.
- Backend baseline: 2 passed.
- Frontend lint: passed.
- Frontend build: passed with the existing chunk-size advisory.

## Known blockers and manual actions

- PostgreSQL-backed migration and persistence verification is blocked until a local PostgreSQL server and client tools are installed/configured and a dedicated RuleTrace development/test database is available.
- D: volume encryption remains unverified. Check with `Get-BitLockerVolume -MountPoint D:` before storing sensitive documents.
- No real authentication provider or malware scanning service was found in the inspected project. These remain public-production blockers; the development identity must remain server-controlled and localhost-only.