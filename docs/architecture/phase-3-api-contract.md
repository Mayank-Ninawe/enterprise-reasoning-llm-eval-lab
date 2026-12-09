# Phase 3 API Contract

Data endpoints are mounted under `/api/v1`. Success objects use `{ "data": ... }`; lists include `{ "data": [...], "meta": { "page", "page_size", "total" } }` where pagination applies. Errors use `{ "error": { "code", "message", "request_id" } }` and never include exception internals.

## System

| Method | Path | Purpose | Responses |
| --- | --- | --- | --- |
| GET | `/` | Service status | 200 |
| GET | `/api/v1/health` | Backward-compatible health | 200 |
| GET | `/api/v1/health/live` | Process liveness | 200 |
| GET | `/api/v1/health/ready` | Database/storage readiness | 200, 503 |

## Cases

| Method | Path | Purpose | Responses |
| --- | --- | --- | --- |
| POST | `/api/v1/cases` | Create draft plus decimal claim | 201, 422 |
| GET | `/api/v1/cases` | Workspace-scoped list; `page`, `page_size` (max 100), search/status/category/merchant/date filters, allowlisted sort | 200, 422 |
| GET | `/api/v1/cases/{case_id}` | Case, claim, document metadata, audit events | 200, 404 |
| PATCH | `/api/v1/cases/{case_id}` | Draft update; body requires current `version` | 200, 404, 409, 422 |
| POST | `/api/v1/cases/{case_id}/submit` | Submit a draft with at least one document | 200, 404, 409, 422 |

Create body fields: `title`, `requester_name`, `merchant`, `category`, decimal string `amount`, uppercase three-letter `currency`, `expense_date`, optional `description`. Workspace, ID, actor and status are server-controlled.

## Documents

| Method | Path | Purpose | Responses |
| --- | --- | --- | --- |
| POST | `/api/v1/cases/{case_id}/documents` | Multipart `file` plus `category` upload | 201, 400, 404, 409, 413 |
| GET | `/api/v1/cases/{case_id}/documents` | List case document metadata | 200, 404 |
| GET | `/api/v1/documents/{document_id}` | Read authorized metadata | 200, 404 |
| GET | `/api/v1/documents/{document_id}/download` | Authorized attachment download | 200, 404 |
| DELETE | `/api/v1/documents/{document_id}` | Soft-delete metadata then remove bytes | 204, 404, 409 |
| POST | `/api/v1/policies/{policy_id}/versions/{version_id}/documents` | Attach a file to a workspace-owned draft policy version | 201, 400, 404, 409, 413 |
| GET | `/api/v1/policies/{policy_id}/versions/{version_id}/documents` | List policy-version document metadata | 200, 404 |

Supported extensions: PDF, CSV, XLSX, XLS, PNG, JPG/JPEG. Maximum file size is 15 MiB by default; per-case limits are 20 files and 100 MiB. File scan status is `not_scanned`; no OCR/extraction is implied.

## Policies and overview

| Method | Path | Purpose | Responses |
| --- | --- | --- | --- |
| GET | `/api/v1/policies` | Filter policy list by search/category/status | 200 |
| POST | `/api/v1/policies` | Create draft policy and initial version/rules | 201, 422 |
| GET | `/api/v1/policies/{policy_id}` | Policy and version history | 200, 404 |
| PATCH | `/api/v1/policies/{policy_id}` | Edit draft metadata or publish/archive | 200, 404, 409 |
| GET | `/api/v1/policies/{policy_id}/versions` | List immutable history and structured rules | 200, 404 |
| POST | `/api/v1/policies/{policy_id}/versions` | Create next version after current version is published | 201, 404, 409, 422 |
| GET | `/api/v1/overview` | Workspace-backed counts; AI metrics are `null` | 200 |

Rule JSON accepts only controlled keys (`limit_amount`, `currency`, `required_evidence`, `category`) and rule types (`threshold`, `required_evidence`, `categorical`, `informational`). It is stored data and is never executed. Published policy versions reject document additions and deletion; document reads/downloads remain workspace-scoped.

## Authorization

Health and root are public. Data routes require a server-derived active principal and centralized role permission. During explicit local development only, that principal comes from configured workspace/subject settings and a matching active database membership. No client-supplied workspace header is trusted. Production startup fails until real authentication and production controls are implemented.