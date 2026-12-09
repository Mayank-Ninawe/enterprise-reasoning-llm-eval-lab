# Phase 3 Threat Model

## Assets and entry points

Assets include workspace case/claim metadata, private uploaded files, policy versions/rules, audit history, database credentials, and local backups. Entry points are JSON API requests, multipart uploads, document downloads/deletes, environment configuration, PostgreSQL, local storage, and backup files.

## Threats and mitigations

| Threat | Mitigation | Evidence / residual risk |
| --- | --- | --- |
| Broken object-level authorization and cross-workspace leakage | Server-derived principal; workspace-scoped repositories; composite ownership FKs; submitter ownership checks; uniform 404 for foreign resources | SQLite API/security tests pass. Live PostgreSQL constraints remain unverified. |
| SQL injection | SQLAlchemy expressions and bound parameters; sort allowlist | No raw SQL built from user-controlled filter/sort values. |
| Path traversal and symlink escape | Generated UUID storage keys; safe display names; root containment checks; reject parent components and symlinks | Windows symlink creation was unavailable to this account; rejection branch was exercised with a mocked symlink signal. |
| Malicious uploads and MIME spoofing | Extension, declared type, signatures/structure; allowlist; never execute or inline serve | Signature validation is not malware scanning. XLS structure is signature-checked only. |
| ZIP bomb / malformed XLSX | Entry count, total expanded size and compression ratio limits; path checks; no extraction | Bounded archive central-directory inspection; no workbook parsing. |
| Resource exhaustion | Actual streamed byte counting; 15 MiB file limit; 20-file/100 MiB case quotas; bounded page sizes | Filesystem free-space exhaustion remains an operational risk. |
| Secret exposure | `.env` ignored; placeholders only in examples; DB URL stored as `SecretStr`; no credentials in frontend | Local secret entry and PostgreSQL password setup remain manual. |
| Insecure document downloads | Workspace check; generated-key resolution; attachment disposition; octet-stream; `nosniff`; no-store | Authorization tests pass on SQLite. |
| CSV formula injection | No CSV export/import or spreadsheet execution is performed by backend Phase 3 | Any future export/preview feature must escape formulas. |
| Error information leakage | Generic error envelopes, request IDs, no stack traces/SQL/path in HTTP responses | Validation logs contain only field locations and error types. |
| Unsafe logging | Request ID filter; do not log file bodies, claim data, DB URL, or credentials | Request access logs include URL path and status from HTTP client/server libraries. |
| CORS / host mistakes | Explicit localhost origins, no credentialed wildcard, TrustedHost allowlist, loopback-only run command | Production origin/host configuration is not available. |
| Production configuration mistakes | `APP_ENV=production` fails closed until provider and controls exist; development identity checks loopback peer and active membership | Not production deployable; no real OIDC/OAuth. |
| Backup exposure | Backups ignored; password prompts; manifest excludes credentials; restore only to fresh `ruletrace_restore_test` | D: encryption state is unverified and backup encryption is not added. |
| Dependency risks | Pinned-compatible ranges, venv-only install, `pip check`, Ruff | No separate vulnerability scan was available/run. |
| Temporary/orphan file leakage | Generated temp keys, failure cleanup, stale temp cleanup method | Persistent orphan reconciliation and delete-pending retry scheduler remain operational follow-up. |

## Production blockers

Before public or external sensitive-document use, integrate a supported OIDC/OAuth identity provider, deploy HTTPS, configure secret management, use managed encrypted database/object storage, verify local/managed encryption controls, add a real malware scanning integration, and test PostgreSQL migrations/tenant constraints in dedicated databases. The current development identity is not authentication for public use. `not_scanned` must not be presented as clean.