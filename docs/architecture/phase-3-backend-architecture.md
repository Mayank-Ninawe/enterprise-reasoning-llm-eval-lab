# Phase 3 Backend Architecture

## Runtime shape

The API is a modular FastAPI application mounted at `/api/v1`. The root and legacy health endpoints are preserved. Normal data operations require a server-derived principal; the browser cannot select a workspace or role.

```mermaid
flowchart LR
  Browser[React application] --> API[FastAPI v1 routers]
  API --> Auth[Local development principal / permission map]
  API --> Services[Case, document, policy, overview services]
  Services --> Repos[Workspace-scoped repositories]
  Repos --> DB[(PostgreSQL via SQLAlchemy)]
  Services --> Storage[Local generated-key storage]
  Services --> Audit[Append-only case events]
```

## Layer responsibilities

- `api/v1/endpoints`: HTTP binding, request validation, dependency injection, response envelopes, and status codes.
- `core`: settings, development identity, centralized role permissions, request IDs, safe error responses, logging, and startup guards.
- `schemas`: strict Pydantic request/response models and controlled policy-rule JSON.
- `repositories`: parameterized, workspace-scoped database operations and bounded filtering/pagination.
- `services`: state transitions, ownership checks, transaction boundaries, storage coordination, and audit events.
- `db`: SQLAlchemy 2 models, tenant-aware foreign keys/checks/indexes, and session construction.
- `storage`: bounded staging, hashing, signature/ZIP checks, generated storage keys, safe resolution, and cleanup.
- `migrations`: Alembic environment and reviewed schema revisions. Application startup does not create tables.

## Workspace authorization

In local development only, `APP_ENV=development` and `DEMO_MODE=true` permit a principal assembled from `RULETRACE_DEV_SUBJECT` and `RULETRACE_DEV_WORKSPACE_ID`. The request peer must be loopback and the configured workspace plus active membership must already exist. The demo seeder creates only that local workspace/membership and refuses to elevate an existing non-admin membership. Production settings currently fail closed because no real OIDC/OAuth provider has been integrated.

Every resource query includes workspace scope. Composite foreign keys bind cases, claims, documents, policy versions/rules, events, and actors to one workspace. Public resource IDs do not authorize access.

## Persistence flow

Case creation stores the case, decimal expense claim, and creation event in one DB transaction. Draft updates require the expected version. Submission is a state transition and requires an attached document. Policy versions are created as new rows; published versions are not edited by application routes.

Uploads stream in bounded chunks into an isolated temporary directory. The server counts bytes and hashes while writing, validates extension/content type/signature and (for XLSX) archive structure, passes the staged file through a pluggable malware-scanner interface, then finalizes to an opaque generated key. The current unconfigured scanner returns `not_scanned`; it never returns `clean`. If the metadata transaction fails, the finalized file is removed as compensation. Parent-row locks serialize case and policy-version quota checks on PostgreSQL.

## Operational limits

The API must be bound to `127.0.0.1` for the local development principal. Local disk encryption, HTTPS, a production identity provider, managed production storage, and a real malware-scanning control are not established. Do not expose this service publicly or use it for external sensitive documents.