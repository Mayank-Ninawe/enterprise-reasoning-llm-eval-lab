# Phase 3 Database Design

## Entity relationship diagram

```mermaid
erDiagram
  WORKSPACES ||--o{ WORKSPACE_MEMBERS : contains
  WORKSPACES ||--o{ CASES : owns
  CASES ||--|| EXPENSE_CLAIMS : describes
  CASES ||--o{ DOCUMENTS : supports
  CASES ||--o{ CASE_EVENTS : records
  WORKSPACES ||--o{ POLICIES : owns
  POLICIES ||--o{ POLICY_VERSIONS : versions
  POLICY_VERSIONS ||--o{ POLICY_RULES : defines
  POLICY_VERSIONS ||--o{ DOCUMENTS : supports
  WORKSPACES ||--o{ DOCUMENTS : scopes
```

## Tables and important constraints

- `workspaces`: UUID primary key, unique slug, status and UTC timestamps.
- `workspace_members`: UUID primary key, workspace FK, unique workspace/subject pair, constrained role/status, no password data.
- `cases`: UUID primary key, unique workspace/case number and workspace/id; constrained lifecycle (`draft`, `submitted`, `awaiting_analysis`); version for optimistic updates; same-workspace membership actor FKs; soft-delete timestamp.
- `expense_claims`: UUID primary key; unique workspace/case pair and composite case FK; `NUMERIC(14,2)` positive amount; three-character currency; one record per case.
- `documents`: UUID primary key; generated unique storage key; exactly one of case or policy-version parent; composite tenant FKs; positive byte size; constrained storage and scan statuses; SHA-256 metadata only.
- `policies`: UUID primary key, workspace FK, draft/published/archived state, composite current-version/workspace FK created after both related tables exist.
- `policy_versions`: UUID primary key, composite policy/workspace FK, unique policy/version number, positive version, effective date range, draft/published/archived state, same-workspace creator FK.
- `policy_rules`: UUID primary key, composite policy-version/workspace FK, unique version/rule code, constrained rule type, JSON configuration validated against an allowlist and never executed.
- `case_events`: UUID primary key, composite case/workspace and actor/workspace FKs, JSON metadata, timestamp and request ID. No API edits/deletes historical events.

## Indexes

Indexes cover workspace member lookup, case workspace/status and created time, merchant lookup, policy workspace/category/status, policy version lookup, document workspace/case, workspace/hash and workspace/policy-version, and case-event workspace/case/time. List APIs use parameterized predicates, bounded page sizes, and explicit sort allowlists.

## Lifecycle and migrations

Case status is not an AI decision. Published policy version rows have no update route; changes create a new version. Documents are soft-deleted in metadata before physical removal; failed physical cleanup remains `delete_pending` for later retry. Uploaded bytes are not stored in PostgreSQL.

Alembic revision `33ba9183482c` creates the initial schema. It was applied to an isolated SQLite scratch database, and offline PostgreSQL DDL compilation confirmed the composite current-version FK is emitted after both tables exist. It has **not** been applied to PostgreSQL because no local server/client is installed or running. SQLite evidence is not PostgreSQL integration evidence.