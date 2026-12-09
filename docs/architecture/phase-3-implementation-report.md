# Phase 3 Implementation Report

Audit date: 2026-12-09

## Implemented

- Modular FastAPI app factory, compatible root/legacy health routes, live/readiness endpoints, safe errors, request IDs, security headers, host/CORS allowlists, and localhost development principal/central permissions.
- SQLAlchemy 2 models and Alembic initial revision `33ba9183482c`: workspaces, members, cases, expense claims, documents, policies, policy versions/rules, and case events. Tenant composite foreign keys, unique/check constraints, indexes, decimal money, and soft-delete fields are present.
- Workspace-scoped case create/list/read/draft update/submit; file upload/list/metadata/download/soft-delete; policy CRUD/status/version history and validated non-executable rule data; database-backed overview counts with AI metrics null.
- Generated-key local upload storage with bounded streaming, hash, signature/MIME checks, XLSX archive limits, compensation, and explicit `not_scanned` status.
- Typed frontend API client, explicit `demo`/`api` mode, API-backed cases, detail, overview, policy library, and New Analysis draft/upload/retry/submit workflow. Existing demo pages/data remain available in demo mode.
- Environment/migration/start/test/backup/restore scripts and architecture/security/deployment documentation.

## Verified evidence

- Environment audit: `docs/architecture/phase-3-environment-audit.md`.
- Before implementation: backend 2 passed; frontend lint/build passed.
- Current backend suite: 23 passed on in-memory SQLite, with one upstream Starlette/httpx deprecation warning.
- Alembic upgrade succeeded on an ignored isolated SQLite scratch database; offline PostgreSQL DDL compilation succeeded. No PostgreSQL server was available, so PostgreSQL migration/constraint/persistence behavior is unverified.
- Frontend lint and production build passed after API integration. Existing Vite warning remains for the large 3D constellation bundle.
- PowerShell syntax parser passed for all newly added scripts. PostgreSQL bootstrap/backup/restore were not run because PostgreSQL tools/server are absent.
- Installed database dependencies in `.venv`: SQLAlchemy 2.1.10, Alembic 1.20.1, Psycopg 3.3.10, Psycopg binary 3.3.10.
- Final backend command: `python -m pytest backend/tests -q` reported 34 passed, 2 skipped, 1 upstream Starlette/httpx deprecation warning. The two skips require `RULETRACE_TEST_DATABASE_URL` and a live database named exactly `ruletrace_test`.
- Final `ruff check backend`: passed. `ruff check backend scripts` reports import-order findings only in the two preserved pre-existing untracked scripts; those files were not edited.
- Final frontend commands: `npm run lint` passed; `npm run build` passed with Vite's existing >500 kB 3D chunk advisory.

## Blocked or incomplete acceptance

- PostgreSQL installation, role/database setup, real migration/upgrade/restart persistence, and dedicated PostgreSQL integration tests.
- Real authentication/OIDC, HTTPS, production secret management, malware scanning, managed storage, and verified drive encryption.
- Frontend API smoke interaction has not been run in a browser against a live PostgreSQL-backed service.
- CSV formula-safe export is not implemented because no API-mode export/import is offered.

## Git and safety

No commits or pushes were performed. Existing untracked utility scripts were preserved. No existing uploads or databases were deleted or overwritten.
Final prerequisite check: `.env` and `data/uploads/` are absent; `psql` is not on PATH and `127.0.0.1:5432` has no listener. No credentials were created or requested.