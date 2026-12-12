# Phase 5A — Policy Retrieval and Evidence-Grounded Reasoning Architecture

**Status:** Architecture proposal; not implemented
**Scope:** Phase 5A only. This document proposes Phase 5B implementation work.
**Repository baseline:** Existing Phase 4 document processing and extraction code, including its current database schema and API behavior.
**Decision-support boundary:** This system should explain evidence-backed reimbursement outcomes and route uncertainty to a person. It must not be presented as an official payment authorization service.

## 1. Goals, boundaries, and evidence standard

The Phase 5 reasoning path is:

> Claim facts → document evidence → applicable policy identification → policy clause retrieval → structured rule evaluation → calculation → independent verification → final explainable outcome

This specification distinguishes:

- **Existing:** verified in source code or migrations in this repository.
- **Proposed:** architecture to implement in a later phase; not a current capability.
- **Synthetic example:** schema illustration only; it is not RuleTrace or organizational policy.

The evaluator is deterministic and uses only validated, versioned rules. It does not treat an LLM response, a similarity score, an OCR confidence value, or a claim field as proof. It must retain the inputs and provenance used for every conclusion. An unresolved, missing, conflicting, unsupported, or unverifiable input results in `needs_review`, not an inferred success.

## 2. Repository audit: existing capabilities and limitations

Paths below are relative to the repository root.

| Area | Existing implementation | Verified behavior | Limitations relevant to Phase 5 |
|---|---|---|---|
| Policy identity and versions | `backend/app/db/models/policy.py`; `backend/app/services/policy_service.py`; `backend/app/repositories/policy_repository.py` | `Policy` has workspace, name, category, parent status, and `current_version_id`. `PolicyVersion` has version number, effective-from/until, summary, status, and creator. `PolicyRule` belongs to a version and stores code, title, description, type, JSON configuration, and priority. | No review or superseded state; effective-until is not accepted by policy request schemas; no clause IDs or source citations on rules; no applicability attributes beyond category and dates; selecting `current_version_id` is not historical date selection. |
| Policy API and validation | `backend/app/api/v1/endpoints/policies.py`; `backend/app/schemas/policies.py` | `/api/v1/policies` supports list/create/get/patch and per-policy version list/create. Responses use a `data` envelope. Rule types are `threshold`, `required_evidence`, `categorical`, and `informational`. Pydantic forbids extra fields. | No rule editing endpoint, draft review, policy retrieval for a claim, rule-schema version, publication validation endpoint, or reasoning endpoint. Rule configuration validation permits JSON numbers as `int`/`float`, which is not an adequate financial representation for the proposed evaluator. |
| Policy lifecycle | `backend/app/services/policy_service.py`; `backend/tests/api/test_policies.py` | Create makes draft policy/version 1. Draft metadata can be edited. The policy can transition draft → published or archived, and published → archived. A subsequent version can be added to a non-archived policy if the current version is not draft; it becomes the current version and the parent policy returns to draft. The existing test confirms prior version/rule history is retained. | Publishing is a direct status patch, without a review step or completeness/clause validation. A new version has no effective-until input. Publishing a new version does not close the prior version’s interval. Parent and version statuses can diverge during version creation. A published version’s rules have no update endpoint, but no database-level immutability guard is present. |
| Policy source documents | `backend/app/db/models/document.py`; `backend/app/services/document_service.py`; `backend/app/api/v1/endpoints/documents.py` | A `Document` belongs to exactly one case or policy version. Draft policy versions accept uploaded policy documents; uploads are scanned/validated, hashed, stored, and enqueued for the existing document-processing pipeline. Upload/delete is blocked for non-draft versions. | Policy source documents are not yet transformed into stable policy clauses and are not linked to rules by excerpts, page, or offset. The configured malware scanner is currently `UnconfiguredMalwareScanner`; production startup is explicitly blocked until production security prerequisites are supplied. |
| Claims and cases | `backend/app/db/models/case.py`; `backend/app/db/models/expense_claim.py`; `backend/app/schemas/cases.py`; `backend/app/services/case_service.py` | Each case has a `version`, status, creator/updater, and soft-delete timestamp. One `ExpenseClaim` per workspace/case stores requester, merchant, category, amount (`Numeric(14,2)`/`Decimal`), currency, date, and optional description. Updates require the case version and are allowed only while draft. | The claim is mutable in place; the version counter does not preserve prior claim values. There are no persisted role/grade, geography, itemized claim lines, tax, or transaction-period aggregates. Those inputs must be explicitly supplied or treated as missing; do not infer them from requester name or description. |
| Document processing and provenance | `backend/app/db/models/document_processing.py`; `backend/app/services/document_processing/`; `backend/app/schemas/document_processing.py` | Processing jobs store pipeline version and input checksum. Per-page text stores page number, extraction method, metadata, OCR engine/version. Structured extraction is versioned JSON. Fields include raw/normalized value, status, confidence score/type, and evidence with document ID, page, source type, exact quote, character offsets, OCR confidence, and spreadsheet coordinates where applicable. | Extraction is heuristic; it is not a normalized cross-document case-fact store. Confidence values such as `0.75` are heuristic and not calibrated probability. Quote/offset provenance exists only for extracted fields; there is no fact-level verification or cross-document reconciliation record. Offsets are page-text character offsets, not document-global offsets. |
| Extraction validation | `backend/app/services/document_processing/extractor.py`; `backend/app/services/document_processing/validation.py`; `backend/app/services/document_processing/normalization.py` | Extracted money uses `Decimal`; extraction reports missing, conflicting, invalid, and needs-review states. Amount evidence is built from the matched page text. Total reconciliation runs only when subtotal, tax, tip, and total are all extracted. Ambiguous dates can be marked needs-review. | The extraction pipeline does not establish that a field supports a claim, choose between claim and receipt values, determine a policy outcome, or calculate reimbursement. It currently does not produce receipt line items. The general extractor can return fields as extracted even when evidence quality is heuristic; reasoning must apply stricter gates. |
| Workspace isolation and permissions | `backend/app/core/auth.py`; workspace-scoped repositories; `backend/tests/security/test_workspace_isolation.py` | Current principal includes one workspace and role. Policy, case, document, and event queries generally filter by `workspace_id`; composite workspace foreign keys reinforce same-workspace ownership. Client-supplied workspace headers do not change the principal. | Current auth is development/demo-local only. Production mode is deliberately rejected by configuration. Existing roles have `policy:write` for owner/admin; reviewer currently has case/policy read only and no review permission. Extend authorization deliberately rather than treating `policy:write` as publication approval. |
| Case events / audit | `backend/app/db/models/case_event.py`; `backend/app/services/audit_service.py`; case and document services | Case events store workspace, case, actor, type, JSON metadata, timestamp, and request ID. Case create/update/submit and case-document add/delete emit events. | Policy lifecycle operations and processing jobs do not currently write events. Events are case-scoped and not an immutable append-only database ledger; no reasoning trace exists. Proposed decision records should be separate from lightweight event metadata and linked to events. |
| API conventions | `backend/app/schemas/common.py`; `backend/app/core/exceptions.py`; endpoint modules | Success responses generally use `{ "data": ... }`; list cases use `{ "data": [...], "meta": { "page", "page_size", "total" } }`. Errors use `{ "error": { "code", "message", "request_id" } }`. Strict Pydantic models reject extra fields. | New endpoints must preserve these envelopes and error conventions. Do not expose raw stack traces, full prompt/document content in operational errors, or success-shaped fallback results. |
| Database/migrations | `backend/migrations/versions/33ba9183482c_initial_schema.py`; `backend/migrations/versions/c51a7d9042ef_document_processing.py`; model definitions | Alembic currently has initial workspace/case/policy/document tables and document-processing tables. Composite workspace FKs and selected checks/indexes are established. JSON is used for policy/extraction payloads. | No reasoning-run, fact snapshot, policy clause, evaluation, or verification tables exist. PostgreSQL is the configured DB, while tests also use SQLite; PostgreSQL-only indexing/search needs a supported test/fallback path. |
| Configuration and dependencies | `backend/app/core/config.py`; `.env.example`; `backend/requirements.txt` | Settings are Pydantic settings loaded from repository `.env`; DB URL is `SecretStr`. Upload and document-processing limits are configurable. No external model credentials, vector database, or runtime for arbitrary rule execution is configured. | Do not introduce paid external services as a prerequisite. Avoid adding secrets or data transmission to `.env`; Phase 5’s deterministic baseline needs no new package. |
| Policies UI | `frontend/src/pages/PoliciesPage.tsx`; `frontend/src/services/api/policies.ts`; `frontend/src/services/api/types.ts`; `frontend/src/app/AppProviders.tsx` | Demo mode uses local demonstration policies. API mode loads persisted policies; it supports create draft, edit draft metadata, publish/archive, and create version. API mode explicitly says rules are stored, not executed. | The UI does not author structured rules or clauses, run validation/review, attach policy source documents in this view, or execute reasoning. API-mode filtering is client-side over the loaded list. Demo policies must not be presented as live policy. |
| Case Detail UI | `frontend/src/pages/CaseDetailPage.tsx`; `frontend/src/components/documents/DocumentExtractionPanel.tsx`; `frontend/src/components/dashboard/ReasoningTrace.tsx` | API mode loads case, polls processing status, displays extraction evidence/validation, and displays case activity. Its reasoning area says “Not available.” Demo trace is explicitly illustrative. | No live reasoning run, fact reconciliation, policy clause citation, verification result, reviewer action, or immutable trace view exists. Do not render the demo trace as a real decision. |
| Evaluation and Overview UI | `frontend/src/pages/EvaluationLabPage.tsx`; `frontend/src/pages/OverviewPage.tsx`; `frontend/src/data/demoExperiments.ts` | Evaluation Lab is static illustrative benchmark data and states that no live evaluation runner has executed. API Overview reports persisted counts and reasoning quality as unavailable; demo Overview includes a marked illustrative trace. | Do not infer a production evaluator, model comparison, or decision-quality metric from mock/demo screens. Phase 5 should make run availability and abstention explicit. |

### Main code paths inspected

- Policy model, API, validation, service, repository, and tests: `backend/app/db/models/policy.py`, `backend/app/api/v1/endpoints/policies.py`, `backend/app/schemas/policies.py`, `backend/app/services/policy_service.py`, `backend/app/repositories/policy_repository.py`, `backend/tests/api/test_policies.py`, `backend/tests/api/test_policy_documents.py`.
- Case, claim, document, evidence, and audit: `backend/app/db/models/case.py`, `backend/app/db/models/expense_claim.py`, `backend/app/db/models/document.py`, `backend/app/db/models/document_processing.py`, `backend/app/db/models/case_event.py`, `backend/app/services/case_service.py`, `backend/app/services/audit_service.py`, `backend/app/services/document_processing/extractor.py`, `backend/app/services/document_processing/validation.py`, `backend/app/schemas/document_processing.py`.
- Workspace/security/configuration: `backend/app/core/auth.py`, `backend/app/core/config.py`, `backend/app/services/document_service.py`, `backend/app/api/v1/endpoints/documents.py`, `backend/tests/security/test_workspace_isolation.py`, `.env.example`, `backend/requirements.txt`.
- Frontend/API: `frontend/src/pages/PoliciesPage.tsx`, `frontend/src/pages/CaseDetailPage.tsx`, `frontend/src/pages/EvaluationLabPage.tsx`, `frontend/src/pages/OverviewPage.tsx`, `frontend/src/components/dashboard/ReasoningTrace.tsx`, `frontend/src/services/api/policies.ts`, `frontend/src/services/api/types.ts`, `frontend/src/app/AppProviders.tsx`.

## 3. Proposed end-to-end architecture

| Layer | Responsibility | Inputs | Outputs / boundary |
|---|---|---|---|
| 1. Claim snapshot | Freeze exactly what the requester submitted at the case version used by this run. | `Case` and `ExpenseClaim` values, case version. | Immutable claim-source facts. Do not overwrite or normalize away submitted values. |
| 2. Document evidence | Read only documents in the case’s workspace; consume completed extraction records and page evidence. | `Document`, latest selected `DocumentExtraction`, `DocumentPage`, processing status. | Raw evidence candidates with exact provenance and extraction status. A failed/not-ready extraction is unavailable, not an empty/clean receipt. |
| 3. Fact normalization | Map input candidates to typed fact names without deciding which source is true. | Claim snapshot and document evidence. | Facts with source kind, raw/normalized values, provenance, confidence metadata, status, and conflict group. Preserve each source candidate separately. |
| 4. Policy identification | Select candidates from integrity-verified `PolicyEffectiveInterval` records derived from append-only `PolicyLifecycleEvent` history. Require workspace, category, inclusive expense-date, and explicit-scope matches. Versions currently labelled `published`, `superseded`, or administratively `archived` are candidates only when a resolved interval covers the date; draft/review versions without a published interval are excluded. Fail closed on missing or invalid lifecycle history/projection. Text relevance, priority, and `current_version_id` never select a version. | Claim expense date/category and explicitly supplied applicability facts. | Zero, one, or multiple candidate policy versions with reasons and resolved interval. Never use text relevance to establish applicability. |
| 5. Clause retrieval | Return human-readable clauses attached to the selected version/rules. | Candidate version IDs, rule IDs, clause IDs, optional clause query. | Exact clause excerpt and stable source citation. Retrieval rank is candidate ordering only, not proof. |
| 6. Rule evaluation | Evaluate a finite declarative schema with typed operators and explicit multi-valued outcomes. | Frozen fact snapshot, selected version, validated rule set. | Per-rule `satisfied`, `violated`, `unknown`, `conflict`, or `not_applicable`; reasons reference fact IDs and clause IDs. |
| 7. Calculation | Perform only explicitly defined, reproducible Decimal arithmetic and currency handling. | Rule outcomes, claim/evidence values, approved conversion inputs if configured. | Decimal inputs, formula, intermediate steps, rounding, result, provenance. No implicit FX rates or guessed totals. |
| 8. Independent verification | Recheck selection, provenance, evaluation completeness, and critical arithmetic from frozen inputs. | Run snapshot plus evaluator outputs. | Separate pass/fail/unknown checks. A failed or unavailable check blocks an eligible/ineligible final result. |
| 9. Outcome and explanation | Reduce validated outcomes under explicit abstention rules and return source-linked reasons. | Evaluation and verification results. | `eligible`, `ineligible`, or `needs_review`, warnings, reasons, clause citations, fact references, run ID. It is decision support, not a payment action. |
| 10. Reviewer workflow | Let an authorized human resolve uncertainty and record the resolution without altering the original run. | Immutable run, cited evidence and policy. | Append-only reviewer action linked to the run; corrections create a new run or case revision. |

### Source separation invariant

Represent claim inputs, extraction candidates, normalized facts, policy clauses, rules, evaluations, verification checks, and final outcome as distinct typed objects. A fact source is either `claim` or `document`; never “choose best value” by default. When claim says `$120` and receipt evidence says `$102`, retain both as separate facts, mark the comparison `conflict`, cite both sources, and abstain unless a validated policy and explicit rule define how that difference is resolved. Normalization may canonicalize units and formatting, but cannot silently replace the source value.

## 4. Policy identity, lifecycle, and historical versioning

### Identity and version selection

- `Policy.id` remains the stable identity within a `workspace_id`. Name/category are descriptive metadata, not identity.
- `PolicyVersion.id` remains the immutable version identity; `(policy_id, version_number)` remains unique. Every run stores the exact policy and version IDs selected, not just the parent’s `current_version_id`.
- A version’s applicability is evaluated against the case **expense date**, using inclusive interval boundaries. The exact date and timezone convention are recorded in the run; this is date-based, not request-time based.
- `current_version_id` means the draft being edited or latest administrative version; it must not be used as a substitute for selecting the version applicable to a historical expense.
- Applicability after publication is authoritative only through the append-only `PolicyLifecycleEvent` history and its validated `PolicyEffectiveInterval` projection. The original `PolicyVersion.effective_from` and `effective_until` are immutable initial publication schedule values, not retrieval predicates or an independent source of truth.
- The candidate query is workspace-scoped, category-matched and resolved-interval-matched. It must include a superseded or administratively archived version when its resolved interval covers the expense date. Add role/grade/geography filters only when such values are explicitly present and the version defines the corresponding scope. Missing scope attributes produce unknown applicability, not a wildcard match.
- Published versions and their rules, clauses, and rule schema are immutable. Revisions create a new version. Historical runs retain references and value snapshots so later changes cannot rewrite past decisions.

### Proposed lifecycle and transitions

The desired administrative version labels are `draft`, `review`, `published`, `superseded`, and `archived`. They describe workflow/history, not the effective-date selector. A `superseded` or `archived` version may still apply to an earlier expense date when the resolved interval says so. Parent `Policy.status` is an administrative summary and must not be used for applicability.

| Current version state | Allowed next state | Conditions |
|---|---|---|
| `draft` | `review` | Schema-valid rules, clause links, effective dates, supported required inputs, and publication checks pass. |
| `review` | `draft` | Reviewer returns it with recorded reason; editing reopens the version. |
| `review` | `published` | Authorized publisher approves the reviewed immutable content. Publication and audit record are atomic. |
| `published` | `superseded` | A successor starts on an explicit date; append lifecycle events atomically to close the predecessor and publish the successor schedule. Do not rewrite the old rules/clauses. |
| `draft` or `review` | `archived` | Administrative cancellation before publication; no applicability interval is created. Preserve source/history. |
| `published` or `superseded` | `archived` | Administrative archival only. It does not withdraw applicability or delete resolved intervals. An applicability change requires a separate lifecycle event. |
| `archived` | `archived` | Administrative status remains archived. An authorized `restore_schedule` may add an applicability interval without unarchiving or changing the immutable version. |

Existing API behavior has draft/published/archived only and permits direct draft-to-published. Phase 5 implementation must add review and safe publication transitions before exposing a `review` button. Migration should map existing draft/published/archived records deterministically; existing published versions are imported as published, not retroactively declared reviewed. Require a human re-review only when an existing version is edited/replaced.

### Effective ranges, supersession, and rollback

`PolicyLifecycleEvent` is the append-only authority for applicability. `PolicyVersion.effective_from` and `effective_until` are immutable initial publication schedule values: `effective_from` is the initial start, and `effective_until` is its inclusive scheduled end or `NULL` for an open-ended schedule. A `publish` event creates that initial schedule. `NULL` means open-ended until an authorized lifecycle event closes or cancels the interval; it does not mean that an interval is immutable forever.

`PolicyEffectiveInterval` is a rebuildable read projection, not a second authority. It is derived by folding each policy’s immutable initial schedules and lifecycle events in sequence order. It stores workspace, policy, version, canonical scope identity/snapshot, inclusive `effective_from` and nullable inclusive `effective_until`, the source lifecycle event(s), and the last folded per-policy sequence/history hash. A version may have multiple non-overlapping projected intervals, for example after restoration. The projection is updated in the same transaction as each applicable event batch. Rebuild must produce the same projection from the immutable schedules and complete event history; it must not infer applicability from current status or mutate version content.

Each event carries workspace, policy/version, type, per-policy monotonic `event_sequence`, event-batch ID where events form one atomic transition, effective date/range as required by its type, targeted source event/interval where needed, predecessor/successor IDs, canonical scope snapshot, actor, request ID, reason, and content hash. Timestamps are audit metadata only and never determine fold order. Event sequences are unique and contiguous per policy; allocation, append, fold, and projection update occur while holding a transaction lock on the workspace-scoped policy row (`SELECT ... FOR UPDATE` on PostgreSQL). The lock serializes lifecycle writes for that policy, then the service re-reads and validates the complete current history before appending. A concurrent writer waits and revalidates; it either commits a fully consistent event batch and projection or returns a conflict with no partial state. Unrelated policies need not be locked.

The fold is deterministic and follows these rules:

1. **`publish`:** Accept only a not-yet-published immutable version with a valid initial schedule and canonical scope. Create its initial interval `[effective_from, effective_until]`, inclusive at both ends; a null end is open. Reject duplicate publication, invalid dates (`effective_until < effective_from`), or an interval overlapping another version of the same policy and scope unless the same atomic batch contains the valid `supersede` transition that resolves the overlap.
2. **`supersede`:** A successor starting on date D closes the specifically referenced predecessor interval at `D - 1 calendar day` and starts the successor on D. Both the predecessor `supersede` event and successor `publish` event, including their projected changes, commit atomically. Inclusive ranges are adjacent and disjoint:

```text
predecessor: [P, D - 1]
successor:   [D, S]
```

   The predecessor target must be open or extend through D, the successor’s initial start must equal D, and there must be exactly one matching predecessor/successor pair in the batch. Otherwise reject the whole batch. No `PolicyVersion` date or published content is changed.
3. **`withdraw`:** W is the first date on which the targeted scheduled interval must not apply. If W is strictly after the interval start and on or before its inclusive end, close it at `W - 1 calendar day`; if W is on or before its start, cancel that future interval so it contributes no applicability. Withdrawal after an interval’s inclusive end, targeting an already closed/cancelled interval, or otherwise having no valid target is rejected as impossible or contradictory. A withdrawal never alters published content and never deletes earlier intervals for that version.
4. **`restore_schedule`:** An authorized event references an older immutable version and defines a new explicit inclusive interval `[D, U]` (`U` may be null), without erasing any earlier interval. For the same policy and scope, truncate a conflicting interval that starts before D and covers D at `D - 1`; cancel a conflicting interval whose start is on/after D and falls within the restoration interval; leave intervals wholly outside the restoration range unchanged. If a conflict cannot be resolved by those deterministic boundaries, reject the event rather than create overlap. Restoration does not implicitly copy or edit version content.
5. After each event/batch, reject duplicate event IDs/sequences, duplicate publication/restoration commands, mismatched batch members, non-monotonic or missing sequence numbers, contradictory targets, invalid ranges, or any result that overlaps another interval for the same policy and scope. Events not defined by this contract are invalid. An event that would be a no-op is rejected rather than silently accepted.

All dates are calendar dates in the recorded expense-date convention; both interval endpoints are inclusive. Scope identity is canonical and immutable for each schedule. If scope intersection/disjointness cannot be proven, treat it as potentially conflicting and fail closed; do not invent scope precedence. An overlap between distinct independently named policies is a runtime policy conflict, not a tie to resolve by interval order.

If event history is malformed, incomplete, contradictory, has a sequence gap, has an invalid hash, or cannot be folded, mark the policy schedule invalid and fail closed. If the projection is missing, stale, inconsistent with the folded history/watermark/hash, or unavailable, retrieval must not fall back to `PolicyVersion` dates or current status: return a surfaced integrity/unavailable error or `needs_review` with a stable lifecycle-integrity reason, and do not produce a decision. Rebuild the projection from the complete immutable source history and verify it before serving retrieval.

For retroactive corrections, authorized lifecycle events affect the effective schedule used by **new** runs, including runs for past expense dates. Every run freezes the selected interval, exact lifecycle event IDs, per-policy event sequence/high-water mark, projection/history hash, and canonical scope. Opening, replaying, or verifying an existing run uses that frozen schedule state and immutable snapshot; a later correction never recalculates or changes its prior result.

For a policy that is not itself a versioned successor, an overlap with another policy/independent policy is a **runtime conflict**, not a single-version interval overlap. Independent policy precedence is not allowed without an approved policy-level precedence/scope construct. If exact scope precedence is absent, retrieval returns all matching policy/version IDs and `POLICY_CONFLICT`; the evaluator and independent verifier both abstain.

The exact organization-level approval policy for emergency withdrawal, retroactive correction, restoration, and independent-policy precedence is not encoded in this repository. These actions require explicit authorization; until approval semantics are configured, reject the action or abstain on unresolved applicability.

## 5. Structured rules: safe, versioned declarative schema

### Canonical rule AST v1

This section defines the only executable JSON shape for rule storage. `PolicyRule.rule_configuration` in Phase 5 is an envelope with exactly these top-level fields:

```json
{
  "schema_version": "policy-rule-ast/1.0",
  "rule": { "...discriminated union value..." },
  "applicability": { "...condition expression or null..." }
}
```

`rule.kind` is the discriminator. The top-level `applicability` and every condition are expressions, not executable code. Supported condition nodes are:

```text
Comparison:
{ "kind":"comparison", "field":"<registered fact field>", "operator":"equals",
  "value":"<typed scalar or bounded scalar array>" }

Existence:
{ "kind":"existence", "field":"<registered fact field>", "operator":"exists" }
or
{ "kind":"existence", "field":"<registered fact field>", "operator":"missing" }

All:
{ "kind":"all", "conditions":[ "<condition node>", "...", ] }

Any:
{ "kind":"any", "conditions":[ "<condition node>", "...", ] }
```

Supported operators are `equals`, `not_equals`, `greater_than`, `greater_than_or_equal`, `less_than`, `less_than_or_equal`, `in`, `not_in`, `exists`, `missing`, `all`, and `any`. `all` and `any` are condition aggregators. `exists` and `missing` test presence of a usable fact candidate set, not truthiness. Unknown/invalid candidates are not usable candidates. Conflicting candidate sets remain visible and contribute `conflict`.

Validate field registration, field data type, operator compatibility, currency/date formats, nesting depth, list cardinality, and schema version on authoring and again immediately before evaluation. Reject extra fields, unknown kinds/operators, float financial values, arrays beyond configured limits, and expressions outside this closed grammar. Never execute Python, SQL, shell, templates, regular expressions supplied by authors, or other general-purpose expressions.

Every executable rule is associated with at least one stable `PolicyClause` through `PolicyRuleClause`; a `clause_id` is not embedded as executable authority inside the AST. Descriptions alone are not executable policy logic.

### Applicability, result, and exception semantics

There are three different concepts:

1. **Applicability** answers whether this rule should be evaluated for this run. An `applicability: null` means unconditional after the policy itself is selected. A false condition makes the rule `not_applicable`. Missing, invalid, or conflicting data needed for applicability produces `unknown` or `conflict`, respectively; it is never coerced to false.
2. **Rule result** is `satisfied`, `violated`, `unknown`, `conflict`, or `not_applicable`. It is produced only after a rule is applicable or when its own applicability condition has a deterministic conflict/unknown.
3. **Exception** is a separate kind that evaluates whether an approved exception trigger is active. An active exception makes the explicitly named target rule(s) `not_applicable` for this run. An exception with missing trigger data is `unknown`; conflicting trigger evidence is `conflict`. The exception itself is never `satisfied` evidence that the target rule is satisfied. The target rule can become `satisfied` or `violated` only from its own data and it is not a success by omission.

An applicable rule that lacks a required input is `unknown`, never `satisfied`. It remains `violated` only when a required fact is present and valid and the rule’s condition conclusively evaluates false.

### Truth-table semantics for `all` and `any`

The child result set may contain `satisfied`, `violated`, `unknown`, `conflict`, and `not_applicable`.

| Aggregator | Child combination | Aggregate result |
|---|---|---|
| `all` | Any child `conflict` | `conflict`; retain all conflict fact/child IDs and evidence |
| `all` | No conflict; any child `violated` | `violated`; retain violating and all other child IDs |
| `all` | No conflict/violated; any child `unknown` | `unknown`; retain unknown child IDs |
| `all` | At least one child `satisfied`; no conflict/violated/unknown; remaining children `not_applicable` or `satisfied` | `satisfied` |
| `all` | Every child `not_applicable` | `not_applicable` |
| `any` | Any child `conflict` | `conflict`; retain all conflict fact/child IDs and evidence |
| `any` | Any child `satisfied` | `satisfied`; retain satisfied child IDs and any independent conflicts already would have preempted |
| `any` | No conflict/satisfied; any child `unknown` | `unknown`; retain unknown child IDs |
| `any` | No conflict/satisfied/unknown; any child `violated` | `violated`; retain violating child IDs |
| `any` | Every child `not_applicable` | `not_applicable` |

For either aggregator, `not_applicable` children do not erase conflict evidence and do not cause a result by themselves. Conflict always has highest precedence. Violation is next for `all`; satisfaction is next for `any`; unknown is next where no conflict or higher-precedence decisive value exists. This precedence is total and is independently testable.

### Exact discriminated-union rule kinds

The following JSON structures are illustrative synthetic policy content, not real organizational policy.

| `rule.kind` and structure | Required inputs | Result | Missing/invalid/conflict behavior |
|---|---|---|---|
| `eligibility`: `{ "kind":"eligibility", "condition":<comparison-or-aggregate> }` | Every field used by condition. | `satisfied` if condition is satisfied; `violated` if conclusively false. | Missing/invalid -> `unknown`; conflict -> `conflict`; `not_applicable` is possible only from an outer applicability expression. |
| `category_restriction`: `{ "kind":"category_restriction", "allowed_categories":["<registered category>"] }` | One normalized claim category fact and no more than one authoritative document category fact if policy requires it. | `satisfied` if value is in list and no contradiction; `violated` if conclusively outside list. | Missing/invalid -> `unknown`; conflicting candidates -> `conflict`. |
| `transaction_cap`: `{ "kind":"transaction_cap", "amount_field":"claim.amount", "limit":"100.00", "currency":"USD", "operator":"less_than_or_equal" }` | Amount and currency in the policy registry scale. | `satisfied`/`violated` by the named operator. | Missing/invalid/unsupported precision/currency mismatch -> `unknown`; claim/evidence amount conflict -> `conflict`. |
| `period_cap`: `{ "kind":"period_cap", "period":"monthly", "amount_field":"claim.amount", "limit":"500.00", "currency":"USD", "employee_field":"employee.employee_id" }` | Complete period expense set, authoritative employee ID, dates, currency, and a completeness marker for each source. | `satisfied`/`violated` after a complete verified aggregate; retains each included fact/run ID. | Missing period coverage or employee identity -> `unknown`; contradictory included amounts/currencies -> `conflict`; no inferred data or requester-name fallback. |
| `currency_restriction`: `{ "kind":"currency_restriction", "allowed":["USD","EUR"] }` | One normalized, explicitly supported currency fact. | `satisfied` if allowed; `violated` if conclusively disallowed. | Missing/invalid/unsupported precision -> `unknown`; conflicting candidate currencies -> `conflict`. |
| `role_scope`: `{ "kind":"role_scope", "roles":["<synthetic grade>"], "as_of_field":"claim.expense_date" }` | Authoritative employee role/grade fact as of expense date. | This kind decides only rule applicability; it does not decide reimbursement success. | Missing/stale/contradictory -> `unknown`/`conflict`; never infer role from name. |
| `geographic_scope`: `{ "kind":"geographic_scope", "regions":["<synthetic region>"], "as_of_field":"claim.expense_date" }` | Authoritative location fact as of expense date. | Applicability only. | Missing/ambiguous/stale/contradictory -> `unknown`/`conflict`; no IP/geolocation inference. |
| `required_evidence`: `{ "kind":"required_evidence", "document_type":"<registered document type>", "minimum_count":1 }` | Case document inventory and extraction status for matching document types. | `satisfied` only with confirmed present and usable evidence; `violated` only after complete inventory establishes absence. | Pending/failed/partial extraction -> `unknown`; multiple contradictory required facts -> `conflict`; no absence inference from pending processing. |
| `exception`: `{ "kind":"exception", "condition":<condition>, "target_rule_ids":["<stable rule ID>"], "effect":"exclude_rule" }` | All fields used by condition plus evidence for the target scope. | When active, explicitly marks target rule(s) `not_applicable`; otherwise target rules remain unchanged. | Missing trigger -> `unknown`; conflict -> `conflict`; active exception never makes another rule satisfied. |
| `approval_requirement`: `{ "kind":"approval_requirement", "condition":<condition>, "approval_field":"approval.record_status", "required_status":"approved" }` | Trigger amount/date/field and an authoritative approval record. | `satisfied` if approved; `violated` if approval is conclusively absent or rejected only under the approved rule semantics. | Missing approval record -> `unknown`; contradictory approvals -> `conflict`; absence is not automatically approval. |
| `effective_date_restriction`: `{ "kind":"effective_date_restriction", "from":"2026-01-01", "through":"2026-12-31" }` | Ambiguous expense date fact and unique historical policy selection state. | Applicability/satisfaction according to inclusive date interval. | Missing/ambiguous expense date -> `unknown`; no match/overlap -> abstain; never use request time as expense date. |

For `period_cap`, the canonical employee fact is `employee.employee_id`, represented as a workspace-specific immutable identifier contract:

```text
source_type = authoritative_employee_directory | approved_hr_export
employee_id = non-empty tenant-scoped opaque identifier
effective_start/effective_end = optional identity validity interval
source_record_id = stable authoritative source record
verified_at = timestamp of identity verification
```

`claim.requester_name`, case creator, email, display name, or document text are not employee identifiers and must never be used to aggregate period expenses or to establish employee identity. Until a trusted employee identity source and exact period-query completeness contract are implemented, a `period_cap` rule is `unknown` and the overall run is `needs_review`. A period_cap rule must therefore provide an authoritative employee ID fact and a complete period data set; it cannot use a claim name, requester, or guessed case count as an aggregate.

Do not treat `priority` as a conflict-resolution instruction. It orders display only. All configured applicable rules run; policy precedence is a separately approved, explicit policy-level construct.

## 6. Policy retrieval

### First implementation recommendation

Use **deterministic PostgreSQL metadata filtering first**. It is the smallest reliable implementation on the existing database and requires no paid service or new package.

1. Filter `Policy` and `PolicyVersion` by the authenticated `workspace_id` in every query.
2. Resolve and integrity-check the `PolicyEffectiveInterval` projection against the complete lifecycle-event history and its per-policy sequence/history hash. Filter the projection by workspace, policy/category, canonical applicability scope, and inclusive expense-date containment (`effective_from <= expense_date` and (`effective_until IS NULL` or `expense_date <= effective_until`)). Do not query `PolicyVersion.effective_until` as an applicability predicate.
3. Do not require the version’s current status to be `published`: include a `superseded` version, and an administratively `archived` version, whenever its verified interval covers the expense date. Administrative archival does not withdraw or delete an interval; only a valid lifecycle event such as `withdraw` changes applicability. Draft/review versions have no published interval and are never candidates.
4. Return every matching policy/version with stable IDs, resolved interval, lifecycle event IDs/watermark/hash, scope inputs, and why it matched. Do not collapse multiple matches without an explicit configured precedence rule.
5. Resolve exact `PolicyRule` records and `PolicyClause` references from each matching version. Return clause ID, policy/version ID, excerpt, document ID, page, and offsets.
   A rule may return multiple clause links and a clause may support multiple rules through `PolicyRuleClause`. Retrieval must include link role and verify both endpoints belong to the same workspace and immutable version.
6. Use exact category/structured metadata as applicability. A text retrieval result can locate clauses only after the applicable version set is known. `current_version_id`, priority, similarity, and publication timestamp are not historical selectors or arbitrary winner rules.

| Option | Role and trade-off | Phase 5 recommendation |
|---|---|---|
| Deterministic metadata filters | Auditable, fast, explainable, and suitable for applicability (workspace/category/date/scope). Depends on complete structured metadata. | **Required baseline and authority.** Missing applicability attributes abstain. |
| PostgreSQL full-text search | Useful to locate clauses within already applicable policy versions. PostgreSQL FTS/GIN requires dialect-aware index migration and SQLite test fallback; rank is lexical relevance, not applicability. | Add only after clause records exist; search cannot change policy selection. |
| Keyword/BM25-style retrieval | Better term ranking for clause discovery; can be implemented locally, but adds index/rebuild/versioning behavior. | Optional later improvement; evaluate against a labeled clause-retrieval set and deterministic no-hit fallback. |
| Vector/semantic retrieval | May find paraphrased clauses but adds embedding generation, model/version drift, storage/index operations, possible tenant-data exposure, and false-positive risks. Similarity does not prove applicability. | **Defer.** No vector store/runtime is present in backend dependencies; README lists retrieval technologies as project goals, not an implemented service. If later justified, use local/open-source embeddings and PostgreSQL extension or a separately approved local index, keep metadata filters mandatory, return clause IDs, and fall back to lexical retrieval/manual review. |

No applicable verified interval -> `needs_review` with `NO_APPLICABLE_POLICY`; do not synthesize a default. More than one applicable version or independent policy -> `needs_review` with all candidate IDs and `POLICY_CONFLICT`, unless an explicitly approved deterministic policy-level precedence rule produces exactly one. Multiple matches within the same policy/scope indicate invalid lifecycle projection and fail closed. Any projection/history mismatch or unavailable lifecycle authority fails closed; never fall back to version dates or choose an arbitrary winner. Missing role/geography required to choose a policy -> `needs_review` with missing fields. Superseded versions remain selectable for historical expense dates covered by their resolved interval. Administrative archival alone leaves applicability unchanged; actual withdrawal is an event. Never use `current_version_id` as the selector.

## 7. Fact model and evidence provenance

### Proposed normalized fact record

Persist or embed this typed shape in each immutable run snapshot. Prefer one candidate row per source/value so conflicts cannot be flattened.

```json
{
  "fact_id": "uuid",
  "field": "receipt.total_amount",
  "data_type": "decimal",
  "raw_value": "$102.00",
  "normalized_value": "102.00",
  "source_type": "document",
  "source_id": "document-uuid",
  "document_id": "document-uuid",
  "page_number": 1,
  "source_quote": "TOTAL $102.00",
  "character_start": 140,
  "character_end": 151,
  "extraction_status": "extracted",
  "confidence": { "score": 0.75, "type": "heuristic" },
  "evidence_verification_status": "unverified",
  "conflict_group_id": null
}
```

For claim facts, set `source_type: "claim"`, point to the immutable case/claim snapshot, and leave document/page/quote/offset values null. A typed source enum should include `claim`, `document`, and (only if later approved) verified external authoritative records. Do not put an arbitrary model-generated value in a source field.

### Status and normalization rules

- Preserve original claim values exactly as submitted in the run snapshot. Normalize into separate fields (ISO dates/currency, Decimal strings, standardized category IDs) while recording the normalization/schema version.
- Preserve extraction field `value`, `normalized_value`, `status`, `confidence_score`, `confidence_type`, and every evidence item. Link document and extraction IDs plus processing job/pipeline version, not only the filename.
- Preserve multiple candidate values as separate facts. Different normalized values for the same semantic field create a conflict group; do not pick the highest confidence automatically.
- A fact without source provenance can be present as user data only if it is explicitly a claim input. A document fact without document ID and verifiable quote/page (or spreadsheet cell reference) is unsupported and cannot support an eligible outcome.
- Currency/date inconsistency is represented as separate conflicting/unknown values with explicit validation reasons. Do not guess locale for ambiguous dates, infer currency from symbol where ambiguous, or perform FX conversion from an unstated source.
- Extraction status and numeric confidence are separate fields. `extraction_status` describes pipeline completion (`succeeded`, `partial`, `failed`) or field usability (`extracted`, `not_found`, `needs_review`, `conflicting`, `invalid`). Numeric `confidence_score`/`confidence_type` describes a heuristic or OCR observation and is never an extraction status.
- A field whose field status is `needs_review`, `conflicting`, or `invalid` cannot satisfy a decision-relevant rule, regardless of its numeric heuristic score. A high heuristic score is not a correction or override. The existing 0.75/0.35 examples are heuristic metadata only.

#### Exact fact/evidence state behavior

| State | Evidence processing behavior | Rule applicability/result behavior |
|---|---|---|
| Missing fact | No claim candidate and no usable document candidate exist. The reason is `missing_fact`, not proof of a false zero or absence. | If no rule can be decided without it, the rule result is `unknown` or policy applicability is `unknown`. Required evidence gets a separate absence determination only after complete document inventory. |
| Invalid fact | Raw candidate exists but normalization validation fails, such as a non-Decimal amount, invalid date/currency, or unsupported precision. Preserve raw value and validation code. | Rule is `unknown` because invalid evidence cannot satisfy or conclusively violate. No invalid candidate becomes a guessed normalized value. |
| Multiple conflicting candidates | Each candidate remains a separate `ReasoningFact` in the same conflict group. Preserve raw/normalized value and source claim snapshot or document/page/quote. | A rule that depends on a field with unequal normalized values is `conflict`. Overall outcome is `needs_review` unless an explicitly approved rule resolves the source class and no alternate conflict remains. Candidate confidence never resolves conflict. |
| Pending extraction | Processing status is `queued`, `processing`, or `retry_wait`, or no terminal extraction exists. Preserve expected document type and no candidate facts. | A rule depending on this extraction is `unknown`; overall outcome is `needs_review` with `DOCUMENT_EXTRACTION_PENDING`. |
| Failed extraction | Job status is `failed`, or no latest usable extraction exists. Preserve error code and job/checksum version, not source text that was never extracted. | A rule depending on the missing evidence is `unknown`, never `satisfied` or `violated`; overall outcome is `needs_review` with `DOCUMENT_EXTRACTION_FAILED`. |
| Partial extraction | Job status is `partial` or extraction validation warns about one or more fields. Available facts remain available only at their own status. | Available facts may support independent rules. Missing/needs-review fields remain `unknown`; conflicting fields remain `conflict`. Partial processing is not complete required-document evidence. |
| Heuristic OCR confidence | Preserve the value under `confidence_type:"heuristic"` or `confidence_type:"ocr"` and the raw extraction evidence. A heuristic/OCR score is metadata, not a calibrated probability of correctness. | No OCR acceptance threshold is defined here and no existing score is used as an approval threshold. Only a separately calibrated and validated model plus an explicitly approved threshold may gate a stated rule; it is never a fallback for missing proof. |
| Missing mandatory document | Complete case document inventory establishes that no matching document is present in a usable state. Pending/failed documents do not count as absence until inventory and processing status are complete. | The required-evidence rule is `violated` only after absence is established. It is `unknown` while completeness or processing is unresolved. A violated evidence rule is not itself a guarantee of the policy-level outcome; use the documented outcome reducer. |

The extractor currently records page-relative character offsets and exact quotes; the run must retain the referenced extraction/page version so those offsets remain interpretable. Quote validation should confirm `page_text[start:end] == source_quote` when offsets are present. If a later reprocess changes text, it creates a different extraction/job and cannot retroactively change the run’s evidence snapshot.

## 8. Deterministic evaluation and calculation

### Evaluation contract

Use pure, side-effect-free functions for rule evaluation and calculation. Each result includes `rule_id`, `rule_code`, `policy_version_id`, `clause_ids`, outcome, typed inputs/fact IDs, evaluation timestamp-independent details, and stable reason/warning codes.

Per-rule outcomes:

- `satisfied`
- `violated`
- `unknown`
- `conflict`
- `not_applicable`

Overall outcomes:

- `eligible`: all required applicable rules are satisfied, required calculations reconcile, and independent verification passes.
- `ineligible`: at least one definitive applicable rule is violated, with no unresolved condition that could change the result; cite the violated rule and evidence.
- `needs_review`: no unique applicable policy, any decision-relevant unknown/conflict, required evidence unavailable, unsupported rule, calculation/verification failure, or required human approval not recorded.

`unknown` is never coerced to `satisfied`. Policy absence, unsupported rule kinds/schema, extraction pending, and unsupported evidence all remain visible reasons. If one rule is definitively violated but a conflicting fact could change the conclusion, overall result is `needs_review`, not `ineligible`.

### Monetary arithmetic

- Parse all financial inputs as Python `Decimal`; persist and transmit decimal strings. Reject non-finite values and invalid precision.
- Add/subtract in the currency specified by the rule and inputs. Compare claim and receipt totals only when currencies match. Cross-currency calculation abstains unless a workspace-approved policy names an explicit conversion source, rate date, rate, precision, and source reference; no built-in, guessed, or live scraped exchange rate.
- Reconcile subtotal + tax + tip to receipt total only when each component is present and the policy/receipt format supports those components. A failed reconciliation is a warning/unknown or review outcome; do not fill absent amounts with zero.
- A reimbursement formula must be explicitly represented in the validated rule schema. Persist operands, formula/rule version, intermediate results, rounding, and result. Do not apply a cap, exception, tax treatment, or currency conversion that is not encoded in an approved rule.

#### Canonical versioned currency-scale registry

The first supported registry is `currency-scale-registry/1.0`. It is immutable by registry version and contains these explicit entries:

| ISO 4217 code | Minor-unit scale | Initial rounding mode |
|---|---:|---|
| USD | 2 | `ROUND_HALF_UP` |
| EUR | 2 | `ROUND_HALF_UP` |
| GBP | 2 | `ROUND_HALF_UP` |
| INR | 2 | `ROUND_HALF_UP` |
| CAD | 2 | `ROUND_HALF_UP` |
| AUD | 2 | `ROUND_HALF_UP` |
| NZD | 2 | `ROUND_HALF_UP` |
| CHF | 2 | `ROUND_HALF_UP` |
| CNY | 2 | `ROUND_HALF_UP` |
| JPY | 0 | `ROUND_HALF_UP` |

Any currency not in the frozen registry is unsupported. A fact or rule that uses an unsupported currency produces `unknown` and abstains. A supported currency with more decimal places than its registered scale is not silently rounded when it is first read: normalization validates that the value either already has no excess precision or that the policy explicitly authorizes rounding at the calculation boundary. Unsupported precision or a missing rounding rule produces `unknown`; binary float values are rejected.

Before any calculation, freeze the registry ID and every referenced currency scale/rounding mode into the run snapshot. A rule may not introduce a new scale or rounding mode outside a separately published and validated rule schema. The snapshot stores the input value, scale, quantize quantum, rounding mode, intermediate unrounded value, intermediate quantized value, and final quantized value. A publication/evaluation deployment that changes rounding metadata must use a new registry or rule-schema version, never overwrite `currency-scale-registry/1.0`.

The existing `Numeric(14,2)` claim column can represent the initial two-decimal currencies without float conversion. JPY is supported only if/when a zero-decimal source fact and rule explicitly validate its whole-unit representation.

## 9. Independent verification

The verifier is a separate module/stage and consumes the frozen run inputs plus evaluator outputs. It must not accept the evaluator’s final decision as evidence.

Required checks:

1. Re-resolve policy applicability from the run’s frozen expense date, scope, lifecycle event IDs, per-policy sequence/high-water mark, and history hash; compare the resulting version IDs and intervals to the evaluator’s selection. Do not compare an old run to the latest schedule.
2. Confirm every referenced rule/clause belongs to that version and workspace.
3. Confirm each document/evidence reference belongs to the case workspace and case, processing completed, page/offset/quote is consistent with the referenced extraction snapshot, and required-document checks account for all attached relevant documents.
4. Confirm every rule applicable to the selected version has exactly one recorded result; no supported/unknown/exception rule was skipped.
5. Recompute arithmetic from frozen input facts and rule parameters. The verifier may share typed DTOs and the canonical decimal/rounding specification, but must use an independent calculation path rather than call the evaluator’s result-producing function. Compare exact quantized result and intermediate values.
6. Check claim-versus-document contradictions and required unknown/conflict conditions are reflected in the final outcome.

For critical money calculations, an independent implementation is justified because the verifier’s purpose is to detect evaluator defects; keep the two paths small and test them against shared published vectors, boundary values, and deliberately injected evaluator errors. Avoid copying the entire policy engine, which would add divergence without meaningful independence.

Verifier outcomes: `passed`, `failed`, `unknown`. A `failed` or `unknown` required check blocks `eligible` and `ineligible` and produces `needs_review` with stable check codes and safe details. Infrastructure exceptions are recorded as a failed run/verification error and returned through the normal error/status contract; never return a success-shaped empty trace.

## 10. Abstention and uncertainty

The engine must return `needs_review` for, at minimum:

- No applicable verified policy interval, overlapping/conflicting policies, or uncertain precedence.
- Required role, grade, geography, category, expense date, or other policy applicability fact missing/ambiguous.
- Mandatory receipt/evidence absent, processing pending/failed, unsupported type, invalid extraction, or any decision-relevant field marked `needs_review` or `conflicting`.
- Claim/document amount, date, currency, merchant, or category conflicts not explicitly resolved by an approved rule.
- Unsupported or unknown rule schema/kind/operator; unsupported reimbursement calculation; unapproved FX conversion.
- Missing mandatory evidence, ambiguous transaction date, arithmetic mismatch, skipped/incomplete rule results, or failed/unknown verifier.
- No unique verified lifecycle interval for the expense date, invalid/unavailable lifecycle history or projection, or missing frozen schedule evidence required to reproduce the run. A superseded or administratively archived label alone does not disqualify a version whose verified interval applies.

Do not present heuristic OCR confidence as calibrated probability or display a fabricated confidence percentage for the final outcome. Return stable machine-readable reason codes and a safe human-readable explanation, required input/document, source fact IDs, policy/version/clause IDs, and verification state.

**API shape (proposed):** `data.status` is a run state (`queued`, `running`, `completed`, `failed`); once completed, `data.outcome` is exactly `eligible`, `ineligible`, or `needs_review`. Include `reason_codes`, `warnings`, `missing_inputs`, `conflicts`, and a `verification` object. The endpoint remains HTTP 200 when a completed run legitimately has `needs_review`; malformed input is 422, inaccessible resources are 404, and execution infrastructure errors use the repository error envelope. Do not overload HTTP success with an eligible result.

**UI shape (proposed):** Show a visible outcome badge and abstention reasons; distinguish “not run,” “processing,” “needs review,” and “failed.” Link each reason to claim input, exact source quote/page/cell, clause excerpt, or verification check. Never hide an unresolved conflict behind a single displayed amount. The current API Case Detail’s “Reasoning and decision: Not available” remains correct until a real run exists.

## 11. Immutable, reproducible reasoning trace

### Canonical snapshot and normalized-fact source of truth

The `ReasoningRun.snapshot_json` is the canonical replay source. It contains the canonical claim snapshot, referenced document/extraction/job IDs and hashes, fact candidates and normalized values, policy/version/lifecycle selection state including resolved interval(s), event IDs, per-policy sequence/high-water mark and history hash, rule ASTs and rule-clause associations, currency registry reference, calculation inputs/results, verifier inputs/results, outcome, engine versions, and timestamp/request metadata. The JSON is serialized in a documented canonical form, and `snapshot_hash = SHA256(canonical_json_bytes)` is the run integrity hash.

`ReasoningFact` and `ReasoningRuleResult` relational rows are not independent authoritative copies. They are queryable projections derived from `snapshot_json`, used for indexing and UI/API filtering. A relational fact may be loaded for a run only if its `(run_id, fact_id, field, raw_value, normalized_value, source_kind, source_id, document/page/quote/offset, status, confidence, conflict_group)` projection exactly matches the corresponding snapshot entry. A rule result row must similarly match the snapshot’s rule result entry. A mismatch is `TRACE_INTEGRITY_FAILURE` and blocks replay/eligible outcome.

The transaction that creates a run writes the run row, canonical snapshot/hashes, fact projections, policy selection, rule result projections, calculations, verifier records, and terminal status in one database transaction when all data is locally available. Queue status transitions and finalization are separate committed state transitions: a queued/running run may not have terminal snapshot data, and terminalization commits snapshot/facts/results/verifier/outcome atomically. Reprocessing a document or updating policy/claim data cannot mutate an existing run snapshot. A rerun starts a new run and new ID/hash.

Integrity validation at replay/verification time:

1. Canonicalize snapshot JSON according to the snapshot schema and engine version.
2. Verify `snapshot_hash == SHA256(canonicalized JSON)`.
3. Rebuild normalized fact and rule projections from snapshot JSON and compare each primary key/content projection byte-for-value.
4. Verify each referenced document checksum/extraction/job and page text/offset/quote snapshot is still consistent with the referenced extraction record or mark the trace `source_unavailable` and non-reproducible.
5. Verify the policy/rule/clause hashes and lifecycle event IDs in the snapshot against the immutable published records that existed for that run.

If integrity validation fails, retrieval may expose the existing trace for diagnosis but the outcome is not eligible for replay verification and is presented as `needs_review`/`trace_integrity_failed`, never silently recalculated.

Each run also freezes:

- Workspace and case IDs; case version and complete claim snapshot.
- Document IDs/hashes, processing-job IDs, extraction IDs/schema/pipeline versions, selected extraction field candidates, and evidence references/quotes/offsets.
- Applicable policy/version IDs, lifecycle schedule/event state, rule schema version, exact rule configuration/content hash, clause IDs, excerpt/source-document references, and retrieval reasons.
- All normalized fact candidates and conflict groups.
- Each rule evaluation, calculation steps, verifier checks, final outcome, reason/warning codes, and reviewer actions as separate append-only records.
- Engine build/version, rule evaluator version, fact-normalizer version, rounding/currency metadata version, creation/completion timestamps, actor, and request/correlation ID.

Do not store only a prose explanation or rerun against “latest” policy when opening a past result. A rerun creates a new run with new input/version references. If the selected historical source bytes or extraction payload are unavailable, mark the trace as not fully reproducible and abstain from claiming verification. Hash canonical snapshots with a documented stable serialization; hashes support tamper detection but do not by themselves prove data authenticity.

Reuse `CaseEvent` for concise events such as `reasoning.requested`, `reasoning.completed`, `reasoning.needs_review`, and `reviewer.action_recorded`, with run ID and safe summary metadata. Store full trace separately. Add events in the same transaction as the state transition where feasible; event writes must be workspace-scoped and actor-attributed. Do not put full document content or secrets in event metadata.

## 12. LLM integration: optional, non-authoritative

| Function | Deterministic baseline | Optional LLM-assisted use | Guardrail |
|---|---|---|---|
| Policy clause classification / candidate extraction | Human authors clauses and typed rules, linked to exact source excerpt. | Suggest clause labels and candidate structured rules from a draft policy document. | Suggestions remain draft, cite page/excerpt, pass typed schema validation, require authorized human review, never auto-publish. |
| Ambiguous-language detection | Publication validator flags unstructured/unsupported rules for review. | Highlight ambiguity or clauses not represented by a rule. | Advisory only; no generated interpretation becomes an executable condition automatically. |
| Evidence summary | UI displays source quotes and deterministic field labels. | Generate a concise summary from already selected, cited facts. | Every sentence carries fact/document references; disallow new claims; validate citations and provide a non-LLM fallback. |
| Outcome explanation | Template explanation from rule results and verification checks. | Rephrase the grounded reason codes for readability. | The template is authoritative; output cannot change status, arithmetic, policy choice, or review requirement. |

**Phase 5 recommendation:** Build deterministic policy authoring/retrieval, typed evaluation, calculation, verification, abstention, and trace first. Defer external or local LLM execution until a later approved phase. No paid model or external endpoint is mandatory. Default processing does not transmit tenant documents outside the deployment. If a model is later enabled, require explicit opt-in, data-residency review, secret-safe configuration, prompt-injection isolation, retention controls, timeout/schema validation, and deterministic fallback. Treat document/policy text as untrusted data, not instructions.

## 13. Proposed API and frontend contracts

All routes below are proposals; they do not exist yet. Preserve API version prefix `/api/v1`, workspace from `Principal`, permission dependencies, strict Pydantic request models, `{ "data": ... }` success envelopes, and `{ "error": { "code", "message", "request_id" } }` failures.

| Capability | Proposed route | Contract notes |
|---|---|---|
| Create/edit draft structured rules and clauses | `PUT /policies/{policy_id}/versions/{version_id}/rules` and clause-specific version routes | Authoring only while draft. Validate schema and source-clause references. Return field-level validation codes using standard request validation behavior. A rule must not publish without a supporting clause or an explicit approved “non-textual” basis. |
| Validate version | `POST /policies/{policy_id}/versions/{version_id}/validate` | Returns validation findings, coverage/unsupported-rule warnings, range conflicts, and readiness; does not change status. |
| Submit for review / reviewer outcome / publish | `POST .../versions/{version_id}/submit-review`, `POST .../review`, `POST .../publish` | `policy:write` can draft; new `policy:review` and `policy:publish` permissions should be separately granted. Audit actor/reason, enforce separation of duties if the workspace adopts that requirement, and publish atomically. |
| Retrieve applicable policies/clauses | `POST /cases/{case_id}/policy-candidates` | Uses server-side frozen/current claim facts and explicit scope. Returns candidate IDs, match/missing reasons, effective dates, clause IDs/excerpts. Never returns other workspaces’ documents. |
| Request reasoning run | `POST /cases/{case_id}/reasoning-runs` | Requires submitted case, selected/referenced ready evidence, and request idempotency key. Return 202 `{data:{run_id,status:"queued"}}`; do not start if required document processing is unfinished without reporting that state. |
| Get run status/result | `GET /cases/{case_id}/reasoning-runs/{run_id}` | Returns status and, when terminal, outcome, reason codes, verification state, citations, and trace summary. Apply case and workspace scope to both IDs. |
| Request independent verification | `POST /cases/{case_id}/reasoning-runs/{run_id}/verify` | Usually performed as part of the run. If a controlled re-verification is needed, create a new immutable verification attempt tied to run/input hashes, not an in-place overwrite. |
| Reviewer action | `POST /cases/{case_id}/reasoning-runs/{run_id}/review-actions` | Reviewer role with explicit permission; action enum such as `accept`, `reject`, `request_information`, plus required rationale. Human action does not alter evaluator outcome or source trace; it appends a separately attributed review record. |
| Full trace | `GET /cases/{case_id}/reasoning-runs/{run_id}/trace` | Paginated/structured sections for claim facts, evidence, policies/clauses, rules, calculations, verifier checks, events. Every resource query scoped by workspace; enforce permissions at each referenced document. |

Consider returning policy and clause candidates with read-only explanations while keeping the execution request separately auditable. Avoid overly large list payloads; use case/version IDs, page limits, and stable ordering. Polling should follow the existing document-processing status pattern, but reasoning work needs its own queue/run state and worker semantics rather than reusing document job rows.

### Frontend evolution (proposed)

- **Policies (`PoliciesPage.tsx`):** Preserve separate demo/API modes. In API mode add draft clause/rule authoring with typed fields, schema validation preview, source-document excerpt linking, review queue, publication result, date-range/conflict feedback, and immutable history. Label imported demo policies as examples. Do not expose a free-form expression editor.
- **Case Detail (`CaseDetailPage.tsx`):** Keep extraction status/panel. Add a “Run reasoning” action for eligible submitted cases, live queued/running/failed/terminal states, comparison of claim and receipt candidates, policy/clause citations, rule results, calculations, verification, abstention reasons, and permitted reviewer actions. Preserve historical runs unchanged.
- **Evaluation (`EvaluationLabPage.tsx`):** Keep illustrative benchmarks labeled as such. Later connect it to a controlled test corpus and evaluator versions; do not present benchmark data as live case outcomes or use the page as an authority for a reimbursement decision.
- **Overview (`OverviewPage.tsx`):** Add persisted run counts and review backlog only after corresponding APIs exist. Continue showing “Unavailable/Not measured” until measured values exist. The demo reasoning trace remains clearly illustrative.
- Reuse `apiRequest` timeout/error handling and TypeScript API types; represent Decimal values as strings (existing case API already returns claim amount as a string). Never coerce financial amounts through JS `Number` for decision logic.

## 14. Security, tenant isolation, and document trust

- Derive workspace solely from the authenticated `Principal`; do not accept workspace IDs as authoritative request fields. Include `workspace_id` in every new repository query, unique key, and cross-entity foreign key where supported.
- Use composite FKs for run→case, run→policy version, rule→version, clause→version, fact→run, and run evidence→document/page/extraction to prevent cross-tenant references at the database layer as well as application layer.
- Add distinct permissions for drafting, reviewing, publishing, running analysis, and reviewing case outcomes. Existing production auth is not configured; do not loosen the production startup guard or treat demo identity as production auth.
- Enforce immutable published policy data in service logic and, where practical, database constraints/triggers or restricted DB operations. Record policy state changes and reviewer actions with actor, request ID, timestamp, reason, and before/after hashes.
- Validate all request structures with strict Pydantic schemas and bounded recursive ASTs. No user-authored code/expression is executed. Treat uploaded policy and expense documents as untrusted bytes and text even after malware scanning.
- Prompt-injection strings, instructions, links, or embedded content inside uploaded files are data only. Do not concatenate policy/receipt text into an instruction context with authority; do not let an LLM access tools or decide outcomes. Extraction output is untrusted until type/provenance validation.
- Enforce document download/extraction access through the same workspace/case/policy-version authorization checks. Re-check ownership when resolving run evidence; opaque IDs do not authorize access.
- Minimize PII in logs and events; redact sensitive content from operational errors. Do not transmit tenant documents or excerpts to an external model by default. Avoid retaining raw prompts/model outputs unless explicitly approved and access-controlled.
- A hash and immutable application record aid auditability but do not substitute for production identity, secure storage, encryption, key management, backup, or tamper-evident audit infrastructure.

## 15. Proposed data model and migration plan

All proposed entities are **not implemented**. Use UUID IDs and workspace-scoped relationships in line with existing models. Prefer existing entities where they already represent the source of truth.

| Entity | Classification | Purpose and key fields | Ownership, constraints, indexes, immutability |
|---|---|---|---|
| `Policy` | Existing and reusable | Stable policy identity: `id`, `workspace_id`, name, category, `current_version_id`. | Keep workspace FKs and `(workspace_id,id)` uniqueness. Parent status should be derived/kept consistent with version lifecycle; never use it alone for applicability. |
| `PolicyVersion` | Existing, extend | Immutable policy version; existing fields plus lifecycle/review metadata as needed, schema/content hash, immutable initial publication schedule (`effective_from`, inclusive `effective_until`, nullable for open-ended). | Keep workspace/policy composite FK and `(policy_id,version_number)` uniqueness. These date fields are inputs only to the initial `publish` event fold, never a post-publication retrieval authority. Published version/rule/clause content cannot be updated/deleted. |
| `PolicyRule` | Existing, extend | Keep existing rule code/title/description/type/configuration/priority; add `rule_schema_version`, executable kind or typed schema discriminator, clause linkage, and possibly normalized applicability scope. | Add unique `(workspace_id,policy_version_id,id)` and retain unique `(workspace_id,policy_version_id,rule_code)`. Validate configuration on write and execution. Published records immutable. Remove meaning of priority as precedence. |
| `PolicyClause` | New proposed entity | Stable clause ID, version ID, clause code, exact excerpt/text, source document ID, page, offsets, extraction/source method, optional section heading, content hash. | Workspace-owned; composite FK to the policy version; add unique `(workspace_id,policy_version_id,id)` and retain unique `(workspace_id,policy_version_id,clause_code)`. Index by version. Immutable after publication. Require valid source-document membership or explicitly documented non-document source. |
| `PolicyRuleClause` | New proposed entity | Relational many-to-many link between `PolicyRule` and `PolicyClause`; fields include workspace, policy version, rule ID, clause ID, link role (`supporting`, `exception`, `scope`), stable association sequence, and content hash. | Primary key `(workspace_id,policy_version_id,rule_id,clause_id,link_role)`. Composite FK to `PolicyRule` uses `(workspace_id,policy_version_id,rule_id)` with target `(workspace_id,policy_version_id,id)`. Composite FK to `PolicyClause` uses `(workspace_id,policy_version_id,clause_id)` with target `(workspace_id,policy_version_id,id)`. Index `(workspace_id,policy_version_id,clause_id,rule_id)`. Multiple link roles for the same rule/clause pair are permitted because the role is part of the uniqueness key; duplicate identical role links are rejected. Cross-version or cross-workspace associations are rejected by both composite FKs and application validation. |
| `PolicyLifecycleEvent` | New proposed entity | Append-only applicability event: workspace/policy/version, event type, unique monotonic per-policy `event_sequence`, optional atomic `event_batch_id`, effective date/range, targeted source event/interval, predecessor/successor IDs, canonical scope snapshot, actor, reason, request ID, timestamp, and content hash. | Composite workspace/policy/version FKs; unique `(workspace_id,policy_id,event_sequence)` and event ID; indexed by policy/sequence. Timestamp is audit metadata, not ordering authority. Append-only; no published content mutation. |
| `PolicyEffectiveInterval` | New proposed rebuildable read projection | One resolved inclusive interval per policy/version/scope: workspace, policy/version IDs, canonical scope identity/snapshot, `effective_from`, nullable inclusive `effective_until`, source lifecycle event IDs, and folded sequence/history hash. A version may have multiple non-overlapping rows after restoration. | Composite workspace/policy/version FKs; index `(workspace_id,policy_id,scope_key,effective_from,effective_until)` and category lookup as needed. Unique interval identity/source key; enforce no overlap within the same policy and scope where supported, with mandatory transactional validation. Derived only from immutable initial schedules plus complete lifecycle events. Update atomically with event batches; rebuildable and verified before retrieval. Missing, stale, corrupt, or mismatched projection fails closed; never fall back to `PolicyVersion` dates/status. |
| `Case` / `ExpenseClaim` | Existing and reusable | Case ID/version and current claim facts. | Current claim is mutable; do not pretend current row preserves history. Require submitted case version to be frozen into each run. |
| `ReasoningRun` | New proposed entity | One execution: `id`, workspace, case, case version, status, outcome, engine/schema/normalizer/currency/rounding versions, request idempotency key, canonical `snapshot_json`, `snapshot_schema_version`, `snapshot_hash`, timestamps, safe failure/reason codes. Also queue lease/attempt fields if worker-backed. | Composite workspace FKs to case; unique `(workspace_id,id)` and idempotency uniqueness; indexes `(workspace_id,case_id,created_at)` and `(status,next_attempt_at)`; terminal snapshot/result immutable. |
| `ReasoningFact` | New proposed entity | Query projection of one source candidate per fact: run ID, fact ID, field/type, raw/normalized value, source kind/ID, extraction status, confidence score/type, verification status, conflict group, document/page/quote/offset/cell refs. | Composite workspace FKs to run and document/extraction where feasible; unique `(workspace_id,run_id,fact_id)`; indexes by run/field/source. Immutable within terminal run and validated against `ReasoningRun.snapshot_json`; never overwrite conflicting candidates with one selected value. |
| `ReasoningPolicySelection` | New proposed entity (or immutable run snapshot section) | Exact selected/candidate policy and version IDs, applicability date/scope inputs, match/abstention reasons, lifecycle event state. | Workspace FKs to run/policy/version; unique run+version+role; indexed by run. Immutable. If stored in JSON only, validate and hash its schema. |
| `ReasoningRuleResult` | New proposed entity | Per-run rule ID/code/version, clause IDs, outcome, inputs/fact IDs, reason codes, calculation reference/details. | Workspace FKs to run/rule/version; unique `(workspace_id,run_id,rule_id)`; indexed by run/outcome. Immutable after terminal run. |
| `ReasoningVerification` / `VerificationCheck` | New proposed entity | Independent verifier attempt and individual checks: verifier version, input hash, check code, status (`passed/failed/unknown`), referenced facts/rules, safe detail. | Workspace FKs to run; unique check key per attempt; index by run/status. Append-only; a retry creates another attempt, not an overwrite. |
| `ReviewerAction` | New proposed entity | Human disposition, actor, permission role, rationale, timestamp, optional requested information and referenced run. | Workspace FKs to run/case/member; index by run/time; immutable append-only. Does not alter run result. |
| `CaseEvent` | Existing and reusable | Add concise reasoning/reviewer event types and safe run references. | Keep workspace/case/actor FKs and time index. It complements rather than replaces detailed trace tables. |
| `Document`, `DocumentProcessingJob`, `DocumentPage`, `DocumentExtraction` | Existing and reusable | Original bytes/hash, processing lifecycle, page text/metadata, structured extraction and provenance. | Reuse current workspace foreign keys, checksums, and extraction versions. Link run facts to exact extraction/job version; do not duplicate or mutate extraction payload to create “normalized facts.” |

### Index and migration notes

- Add indexes starting with `workspace_id`; include category/scope and resolved interval date columns used by candidate selection. Status indexes are administrative only, never applicability filters.
- Fold lifecycle events in unique, contiguous per-policy sequence under a policy-row transaction lock. For rows in the same policy/scope, the null-safe inclusive overlap predicate is `(left.effective_until IS NULL OR right.effective_from <= left.effective_until) AND (right.effective_until IS NULL OR left.effective_from <= right.effective_until)`; a null end is open-ended. A successor starting on D must resolve the predecessor end to D minus one calendar day. A portable exclusion constraint is not assumed; PostgreSQL-specific range constraints need equivalent application validation and PostgreSQL concurrency tests. SQLite tests do not establish row-lock behavior.
- Use database `JSON` for portable snapshots initially or PostgreSQL `JSONB` only with an explicit dialect/migration and test path. Do not add a vector extension in the baseline.
- Enforce FK delete restrictions for published version/rule/clause/run history; never cascade-delete audit evidence needed for historical decisions. Document retention/deletion policy is an unresolved operational requirement.
- Migration sequence: add nullable/versioned fields and new tables, backfill deterministic defaults for existing policy rules/versions, validate historical rows, then make required fields non-null. Do not invent source clauses for old rules; mark them non-executable/unreviewed until an authorized human links and approves source text.
- Backfill one initial `publish` event for each existing published version from its immutable `effective_from`, `effective_until`, and scope; assign deterministic per-policy sequence values from stable version identity, never timestamps. Do not infer supersession or withdrawal from current status. Fold and validate the resulting schedules; missing/invalid dates, uncertain scope, or overlap marks that policy schedule invalid and retrieval fails closed until an authorized event history resolves it.

## 16. Test and acceptance design

Tests should use deterministic fixtures with synthetic policy clauses clearly marked as test data. Assert IDs, statuses, and provenance—not just prose messages.

| # | Scenario | Expected outcome / acceptance |
|---|---|---|
| 1 | Valid claim under one published applicable policy; receipt evidence agrees; every rule and verifier check succeeds. | `eligible`; exact policy/version/rule/clause IDs and fact/document/page/quote references in trace; independent calculation matches. |
| 2 | Evidence-backed expense exceeds an applicable cap. | `ineligible` only when all required facts are valid and no unresolved conflict; record Decimal comparison, limit, rule, clause, and quote. |
| 3 | Mandatory receipt is absent after case documents are fully enumerated and processing state is complete. | Required-evidence rule `violated`; outcome follows approved rule semantics (normally `ineligible` or reviewer-required policy), not an implicit default. Pending/failed processing instead yields `needs_review`. |
| 4 | Claim amount differs from receipt amount. | Preserve both candidate facts; mark conflict; `needs_review`; neither source silently wins. |
| 5 | Claim date differs from receipt transaction date or is locale-ambiguous. | Preserve source dates; conflict/unknown with exact quotes; no policy selection based on an unresolved date; `needs_review`. |
| 6 | Claim and document currencies differ or only an ambiguous currency symbol exists. | No conversion or symbol guess; rule is unknown/conflict; `needs_review`. |
| 7 | Two applicable policies or overlapping published versions conflict. | Return all candidate IDs and `POLICY_CONFLICT`; no priority/similarity winner; `needs_review`. Publication-time overlap validation rejects the new schedule. |
| 8 | Historical expense falls under a prior effective version after a later version was published. | Select the version whose verified `PolicyEffectiveInterval` covers the expense date; cite its immutable content and source events; do not use `current_version_id` or current status as the selector. |
| 9 | Superseded policy/version is outside its resolved effective range. | It is not selected for that expense date. A superseded or administratively archived version inside its verified interval remains selectable; any unresolved history/projection -> fail closed and `needs_review`. |
| 10 | Role/grade/geography needed for applicability is missing. | Candidate policy marked unknown/missing attribute; `needs_review`; do not use a broad fallback. |
| 11 | OCR is low-confidence/needs-review for a decision-relevant amount/date. | Fact status and heuristic confidence preserved; rule unknown; outcome `needs_review`; no confidence treated as calibrated probability. |
| 12 | Rule operator/kind is unknown, malformed, or unsupported by runtime schema. | Authoring/publication rejects it; if legacy data reaches execution, run fails safely or `needs_review` with stable unsupported-schema code; never evaluate arbitrary code. |
| 13 | Deliberately inject arithmetic mismatch or altered evaluator intermediate result. | Independent verifier detects mismatch and blocks both `eligible` and `ineligible`; trace includes failed check and inputs. |
| 14 | A rule has no source clause, or an explanation contains a conclusion without linked facts/policy. | Validation blocks publication or verifier fails; unsupported conclusion is not emitted as authoritative. |
| 15 | User from workspace A submits case/run/document/policy IDs from workspace B. | Return repository-standard 404/403 behavior; no data or excerpt disclosure; DB composite constraints reject cross-tenant links. |
| 16 | Attempt to edit/delete published policy content or upload/delete its source document. | Request rejected; historical version/rule/clause/hash remain unchanged; lifecycle event is recorded for allowed transition. |
| 17 | Repeat historical run retrieval after policy, claim, extraction, or engine updates. | Original snapshot, hashes, facts, selected versions, outputs, and verifier checks remain byte-/value-stable; a rerun is a distinct run ID. |
| 18 | Optional model is unavailable, times out, returns malformed schema, or emits uncited text. | Deterministic run remains available; optional suggestion/explanation is discarded with safe warning; model cannot affect rule outcome or verification. |
| 19 | Author a rule using `applies_when` or a second alternate AST shape. | Reject with schema validation before draft save/publication; accepted rule config uses only `policy-rule-ast/1.0` with top-level `schema_version`, `rule`, and `applicability`. |
| 20 | Execute each exact rule kind and valid/malformed discriminated union. | Accepted kinds produce the specified result only for valid typed fields. Unknown kind, extra field, float amount, bad date/currency, or malformed condition is rejected or returns `needs_review`/unsupported-schema if legacy data reaches runtime. |
| 21 | Evaluate `all` and `any` against every truth-table combination of child outcomes. | Conflict preempts all combinations; `all` violation/unknown/satisfaction/NA follows the table; `any` satisfaction/unknown/violation/NA follows the table. Conflict fact and child IDs remain in snapshot/results. |
| 22 | One rule links to two clauses and one clause links to two rules. | Both associations load; trace lists distinct link roles and source excerpts; cross-version/cross-workspace association is rejected. |
| 23 | Rule applicability is false, unknown, or conflicting. | False yields `not_applicable`; missing/invalid applicability fact yields `unknown`; conflicting applicability facts yield `conflict`. The rule body is not evaluated as satisfied merely because applicability is unresolved. |
| 24 | Exception trigger is active, missing, or conflicting. | Active trigger marks only explicitly named target rules `not_applicable`; missing trigger yields `unknown`; conflict yields `conflict`; no target or exception is fabricated as satisfied. |
| 25 | Concurrent users publish overlapping versions or record lifecycle events for the same policy. | Per-policy lock and sequence recheck serialize writes; one valid transaction wins or a conflicting event batch is rejected with no partial event/projection update. |
| 26 | A published version is superseded or withdrawn. | Append-only events fold into `PolicyEffectiveInterval`; the version/rules/clauses retain original hashes and no in-place mutation occurs. Existing run snapshots remain reproducible. |
| 27 | Retrieve a run after policy or document reprocessing. | Snapshot hash remains unchanged and projections match snapshot JSON. Reopened run uses the original extracted document/lifecycle state. A re-run has a new ID/hash. |
| 28 | Tamper with a snapshot or relational `ReasoningFact`/rule-result projection. | Integrity validation detects hash/projection mismatch and marks the trace `trace_integrity_failed`; replay must abstain. |
| 29 | Currency is USD with 2 decimals, JPY with 0 decimals, or an unsupported currency/precision. | Supported registries quantize and round as frozen; unsupported currency or excess precision yields `unknown`/`needs_review`, never float conversion or guessed precision. |
| 30 | Rounding registry or rule schema changes between runs. | Each run stores exact registry/schema/rounding version and result; a rerun can use the new version, but the historical run does not change. |
| 31 | Document extraction is missing, pending, failed, partial, or low-confidence heuristic. | Missing remains unknown; pending/failed return `needs_review`; partial is field-specific; heuristic score is never interpreted as calibrated probability or used as an undocumented acceptance threshold. |
| 32 | Predecessor and successor versions meet at successor date D. | The resolved predecessor interval ends at D - 1 and successor interval starts at D. D - 1 selects only predecessor, D selects only successor, and D + 1 selects successor while covered; no date belongs to both. |
| 33 | A supersede batch has a mismatched successor start or fails to close the predecessor at D - 1. | The whole event batch is rejected atomically; immutable `PolicyVersion` date columns remain unchanged and no partial projection is visible. |
| 34 | `PolicyRuleClause` links a rule/clause pair, including two different link roles. | The pair is accepted once per distinct role; cross-workspace/cross-policy-version endpoints and duplicate identical role links are rejected. |
| 35 | Period aggregation is requested before an authoritative employee identity source exists. | `employee.employee_id` is absent; `period_cap` is `unknown` and the run is `needs_review`. `claim.requester_name` is not used. |
| 36 | OCR field is needs_review or conflicting while heuristic score is high. | Field cannot satisfy a decision-relevant rule. Rule remains `unknown` or `conflict` according to status, and outcome is `needs_review`. |
| 37 | An originally open-ended predecessor is superseded by a successor starting on D. | The initial null end is resolved to D - 1; the successor begins on D; both interval projection changes and the paired events commit atomically without mutating version date columns. |
| 38 | Retrieve expenses immediately before, on, and after successor date D. | D - 1 selects predecessor; D and D + 1 select successor where its interval covers those dates; inclusive boundaries yield no overlap or gap. |
| 39 | Withdraw a version before its interval begins and after its interval has begun. | Withdrawal at/before start cancels the future interval; withdrawal W after start closes at W - 1. The version does not apply on or after W, and earlier applicability remains intact. |
| 40 | Restore an older immutable version using a new interval. | `restore_schedule` creates a distinct interval and source event; conflicting schedule is closed/cancelled as specified; original historical interval and version content remain unchanged. |
| 41 | One immutable version has multiple non-overlapping intervals separated by withdrawal/restoration. | Projection contains each interval independently; dates in gaps do not match, and each covered date resolves to that same version with the relevant event provenance. |
| 42 | Two concurrent lifecycle transactions target the same policy. | Per-policy locking and monotonic sequence allocation serialize them; valid non-conflicting events commit in deterministic order, while a conflicting second write is rejected with no partial projection. |
| 43 | Duplicate, contradictory, impossible, or sequence-gap lifecycle events are submitted or found during replay. | Reject the event/batch or mark history invalid; do not silently accept a no-op, infer ordering from timestamps, or serve an applicability result. |
| 44 | A superseded version’s resolved interval covers a historical expense date. | Retrieval returns that version despite its current `superseded` status and cites the frozen interval/event state; no current-version/status filter excludes it. |
| 45 | An applicable version is administratively archived without a withdrawal event. | Archival does not remove/change its interval; retrieval remains governed by the verified interval, and no applicability change is inferred from status. |
| 46 | A later supersede, withdrawal, or retroactive correction is recorded after a reasoning run completes. | New runs use the corrected schedule; the existing run’s snapshot, selected interval/event watermark, hash, and outcome remain unchanged and replay against its frozen schedule. |
| 47 | Effective interval projection is missing, stale, corrupt, or mismatches lifecycle history. | Retrieval fails closed with a stable integrity/unavailable reason; it never falls back to `PolicyVersion` date columns, status, timestamps, or an arbitrary winner. |
| 48 | Lifecycle folding would create overlapping applicability intervals for the same policy and scope. | Reject the complete event batch and preserve the prior valid projection; no overlapping interval becomes queryable. |

Also test inclusive effective boundaries, Decimal rounding boundaries, all operators’ missing/conflicting semantics, idempotency, queue retry/lease expiry, rule coverage, quote/offset consistency, and role permissions. Run PostgreSQL integration tests for locks/composite constraints/FTS separately from SQLite unit tests; do not claim a SQLite pass proves PostgreSQL locking behavior.

## 17. Phase 5B implementation breakdown

No implementation is part of this Phase 5A document. The sequence below minimizes rework and defines independently verifiable checkpoints.

| Subphase | Objectives and expected modules/files | Dependencies / database / API | Tests and acceptance | Suggested checkpoint |
|---|---|---|---|---|
| 5B.1 Contracts and policy lifecycle | Define typed rule AST, schema version, stable clause/source contract, lifecycle transition matrix, per-policy monotonic event ordering/fold semantics, and publication validation. Specify the append-only `PolicyLifecycleEvent` and rebuildable `PolicyEffectiveInterval` contracts, including immutable initial schedule inputs, event-batch atomicity, integrity watermark/hash, and fail-closed behavior. Extend policy schemas/service/repository/API and add pure fold/validator modules and tests. Update the Policies UI only when backend contracts stabilize. | Depends on existing policy models/API. Migration: event table, interval projection, sequence/lock contract, lifecycle/review metadata and clause linkage. API: draft authoring, validation, review/publish/lifecycle actions. No new runtime dependency. | Schema compatibility/unknown-key/operator rejection; missing source clause; valid/invalid event folds; sequence gaps/duplicates; inclusive boundary and overlap checks; concurrency; projection rebuild/integrity; immutable published content. Acceptance: no arbitrary code; old rules explicitly non-executable until reviewed; event history is the sole post-publication schedule authority. | Commit after schema/API and migration tests pass; keep migration reversible where safe. |
| 5B.2 Clause/source anchoring | Store clause IDs, excerpts, source document/page/offsets and hashes; link structured rules to clauses. Reuse existing policy-version documents and extraction/page evidence. | Depends on 5B.1 and document processing. Migration: `PolicyClause` and source FKs. API: list/create/update draft clauses and resolve excerpt. No external model. | Exact quote/offset, wrong-document/workspace, reprocess version, missing source, PDF page and spreadsheet-source cases. Acceptance: every executable rule has a resolvable source clause or an explicitly approved non-text source. | Commit once clauses round-trip and publication gates enforce links. |
| 5B.3 Claim snapshot and fact normalization | Freeze claim version and map claim/document candidates into typed facts while preserving provenance/conflicts. Add fact DTO/normalizer and run snapshot support; do not alter source extraction results. | Depends on existing case/document extraction and 5B.2. Migration: initial `ReasoningRun` snapshot and optional normalized fact table. API: read-only fact preview may be added. No new dependency. | Claim vs receipt disagreement, missing/conflicting/invalid values, offsets and quote provenance, OCR status, case-version race. Acceptance: no source overwrite or unsupported fact. | Commit after fixture snapshots are stable and traceable. |
| 5B.4 Applicable policy retrieval | Implement workspace/category/scope filters through integrity-verified `PolicyEffectiveInterval` rows, inclusive expense-date matching, all-candidate reporting, lifecycle provenance, and clause retrieval. Never filter to current `published` status or use version date columns as the post-publication selector. | Depends on 5B.1 lifecycle events/projection, clauses, and normalized applicability facts. API: candidate retrieval. PostgreSQL FTS only as optional clause search; no vector dependency. | Same-tenant and foreign-tenant, inclusive dates at boundaries, no match, multiple independent-policy matches, missing scope, superseded and archived versions with applicable intervals, invalid/missing projection. Acceptance: verified metadata/intervals determine applicability; all results cite version, interval, and event provenance; corruption fails closed. | Commit after PostgreSQL integration verifies locking/selection and SQLite fallback tests pass. |
| 5B.5 Deterministic rule evaluator and arithmetic | Implement operator registry, rule-by-rule evaluation, Decimal caps/reconciliation/calculation, reason codes and outcome reducer. Add pure modules, typed response models, unit tests. | Depends on 5B.1–5B.4. Persist rule results via `ReasoningRun` snapshot or new `ReasoningRuleResult`. API: no final run exposure until trace contract is stable. No new dependency. | Each supported kind/operator, unknown/conflict propagation, currency mismatch, rounding boundaries, missing evidence, unsupported schema. Acceptance: deterministic result for fixed inputs/schema; no float financial arithmetic. | Commit with immutable test vectors and no app/UI “eligible” result before verifier exists. |
| 5B.6 Queue, run API, verifier, trace | Add run lifecycle/worker with lease/retry semantics patterned on document jobs, but separate tables; persist independent verification and complete trace, including exact lifecycle event IDs, per-policy sequence/high-water mark, resolved intervals, scope, and schedule hash; create status/result/trace endpoints and case events. | Depends on 5B.3–5B.5. Migration: queue/run, facts/results/checks/events as finalized. API: 202 create, status/result, trace; idempotency. Reuse existing DB queue patterns, not document job type. | Inject verifier failures, missing rule results, queue retry, stale worker, idempotency, terminal immutability, frozen schedule snapshots and replay, API envelopes. Acceptance: no non-review final decision without successful verification; later schedule events cannot mutate old runs; errors surfaced, no silent fallback. | Commit after PostgreSQL worker/integration tests and full security isolation tests. |
| 5B.7 Reviewer UI and permissions | Add review permission/action API and show real runs/abstentions/clauses/evidence in Case Detail; update Overview counts only from real APIs. Keep Evaluation Lab’s benchmark demo distinct. | Depends on stable run/trace contracts and production-appropriate identity review. Migration: reviewer actions/permissions if not included earlier. API: review action. Frontend uses Decimal strings, never numeric decision math. | Role matrix, unauthorized action, conflict display, review append-only history, loading/failed/needs-review states, API/demo separation. Acceptance: UI citations navigate to authorized source and never styles demo trace as live result. | Commit after browser/API tests verify live and demo modes remain distinct. |
| 5B.8 Optional LLM assistance (deferred; separate approval) | If later approved, add candidate extraction/advisory explanation behind opt-in interface with local deterministic fallback and reference validator. | Not required for Phase 5 baseline. Requires privacy/security/data-residency review; no mandatory paid service. | Unavailable/malformed/injected model output; uncited statement rejection; confirm model cannot write published rule or final outcome. | Separate feature checkpoint; do not block deterministic Phase 5 completion. |

### New dependencies

None are required for the deterministic architecture. Existing FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, and Python `Decimal` suffice. PostgreSQL full-text search is a database capability; gate any PostgreSQL-specific schema/index behind migration support and a test fallback. Add vector/model packages only after a separately justified, privacy-reviewed decision.

## 18. Architecture decision records

### ADR-01 — Deterministic evaluator is the decision authority

- **Decision:** Only validated deterministic rules plus verified inputs can produce `eligible` or `ineligible`.
- **Alternatives:** Let an LLM decide; let an LLM decide then have a verifier sample-check; deterministic baseline plus optional LLM advisory.
- **Trade-offs:** Less flexible for ambiguous prose, but repeatable, testable, auditable, and no required paid service.
- **Rationale:** Expense decisions require exact policy/evidence/calculation trace. LLM outputs can be unavailable, inconsistent, or injection-influenced and cannot establish truth.

### ADR-02 — Event-resolved metadata-first policy retrieval; lexical search is secondary

- **Decision:** Hard-filter workspace, category, explicit applicability attributes, and inclusive expense date using the integrity-verified `PolicyEffectiveInterval` projection derived from append-only lifecycle events. Do not filter by current published status or query version date columns as the post-publication authority. Use PostgreSQL lexical/full-text search only for clause discovery within that set.
- **Alternatives:** Pure full-text search; external BM25 service; vector retrieval as initial selector.
- **Trade-offs:** Requires complete event history and a valid projection; missing or inconsistent lifecycle state fails closed. Avoids relevance-based false applicability, external cost, and operational/model drift.
- **Rationale:** Similarity or rank is not proof that a policy applies. No backend vector search implementation/dependency exists today.

### ADR-03 — Versioned declarative rule AST

- **Decision:** Use closed typed rule kinds/operators, a versioned JSON schema, Decimal-string amounts, clause references, and validation before publish and evaluation.
- **Alternatives:** Free-form text interpreted at runtime; arbitrary expressions; one-off per-rule Python handlers without a shared contract.
- **Trade-offs:** New rule types require a versioned code/schema release; this restricts unsafe flexibility but makes all executed behavior reviewable.
- **Rationale:** User-provided Python/SQL/shell/expression execution is out of scope and unsafe. Existing JSON rule configuration is a storage starting point, not a sufficient execution contract.

### ADR-04 — Preserve source candidates and provenance as first-class facts

- **Decision:** Keep claim and document values separate, record normalization separately, retain conflicting candidates, exact source quotes/offsets and extraction metadata.
- **Alternatives:** Merge into one canonical claim value; choose highest confidence; store one flattened JSON summary.
- **Trade-offs:** More trace data and explicit review cases; avoids losing disagreement or its original source.
- **Rationale:** Existing extraction already preserves useful page-level evidence, while claims are stored separately and mutable. Silent substitution would undermine evidence-grounded conclusions.

### ADR-05 — Event-resolved historical intervals and immutable run snapshot

- **Decision:** `PolicyLifecycleEvent` is the append-only post-publication applicability authority; immutable version dates seed initial publication only. Select verified `PolicyEffectiveInterval` rows by workspace, expense date, and explicit scope; store the selected intervals, event IDs, sequence/high-water mark, and history hash in every run. Superseded/archived status is not a selector.
- **Alternatives:** Always use `current_version_id`; query `PolicyVersion` dates/status directly; re-evaluate old cases against current policy; mutate old rules/versions on schedule change.
- **Trade-offs:** Requires deterministic event folding, transactional sequence/locking, a rebuildable projection, integrity checks, and snapshot storage; supports multiple intervals per version and reproducible historical reasoning.
- **Rationale:** Current version is administrative, not necessarily effective for historical expense. Immutable version dates cannot express supersession, withdrawal, or restoration while preserving the original schedule. Existing date fields are not yet enforced through write APIs.

### ADR-06 — Decimal arithmetic; no implicit currency conversion

- **Decision:** Use `Decimal`, explicit currency, versioned rounding, and no FX unless an approved source/rule/rate reference is supplied.
- **Alternatives:** Binary float; convert using a default/live exchange rate; assume claim currency.
- **Trade-offs:** Currency metadata and explicit data are required; avoids precision error and invented rates.
- **Rationale:** The existing database already stores claim amounts as `Numeric(14,2)`/`Decimal`; policy JSON currently allows floats and must be tightened.

### ADR-07 — Independent verifier re-derives critical checks

- **Decision:** Separate verifier stage re-resolves policy selection, checks provenance/rule coverage, and independently recomputes critical arithmetic from frozen input. It may share DTOs/specification but not call evaluator result functions.
- **Alternatives:** Trust evaluator; duplicate all evaluator code; independently re-check only arithmetic.
- **Trade-offs:** A narrow second calculation path adds maintenance and test vectors; duplicating the entire engine risks inconsistent semantics. A narrow verifier may not catch every shared-spec defect.
- **Rationale:** The verifier must be capable of detecting evaluator implementation faults. Keep independence focused and require failure injection tests.

### ADR-08 — `needs_review` is a first-class outcome

- **Decision:** Unknowns, conflicts, unsupported conditions, missing evidence, and failed/unknown verification abstain. Return machine-readable reason codes and citations.
- **Alternatives:** Guess success; guess failure; return only generic HTTP error.
- **Trade-offs:** More human review and lower automated completion; prevents unsupported confidence and preserves useful partial results.
- **Rationale:** The repository’s extraction layer already exposes `not_found`, `needs_review`, `conflicting`, and `invalid`; reasoning should propagate rather than erase them.

### ADR-09 — Workspace isolation in every layer

- **Decision:** Derive workspace from principal, filter every lookup, carry workspace in new rows/FKs/unique constraints, and re-check document access for trace endpoints.
- **Alternatives:** Rely on UUID opacity; filter only at HTTP edge; infer tenant from supplied IDs.
- **Trade-offs:** More composite keys and query predicates; defense in depth against cross-tenant access.
- **Rationale:** Existing models/repositories and isolation tests already use workspace-scoped queries and composite foreign keys. New reasoning/evidence entities must preserve this invariant.

### ADR-10 — Defer vector retrieval and LLM execution

- **Decision:** Do not add vector retrieval or model dependency to Phase 5 deterministic baseline. Consider later only with measured recall need, opt-in and data/privacy review.
- **Alternatives:** External embedding API; local embedding model; PostgreSQL vector extension; lexical only forever.
- **Trade-offs:** Initial clause paraphrase recall may be lower; avoids new service, model drift, tenant-data export, and similarity-as-authority risk.
- **Rationale:** Deterministic metadata and clause IDs are adequate for first implementation; README’s planned retrieval stack is not evidence that these services are deployed.

## 19. Risks, open decisions, and assumptions

1. **Policy precedence is unknown.** The repository has category and dates but no organization-wide ordering, exception precedence, grade/geography source, or tie-breaker. The safe default is conflict/`needs_review`; business owners must approve explicit semantics.
2. **Historical claim revisions are not retained.** Each run must freeze a case/claim snapshot. Whether to add a first-class claim-revision table is an implementation decision; the minimum acceptable requirement is immutable run snapshots tied to `Case.version`.
3. **Policy source clauses need human curation.** Current policy documents may be uploaded and extracted, but there is no verified clause segmentation. Do not auto-trust OCR or LLM-generated rules; reviewer approval is required.
4. **Published interval correction policy needs owner input.** Define approved handling for retroactive correction, emergency withdrawal, and rollback. Until then, unresolved date selection abstains.
5. **Current role permissions are insufficient for publication/review separation.** Add explicit permission(s) and verify production identity/role mapping before enabling the workflow outside local demo mode.
6. **Production security prerequisites are intentionally missing.** The repository configuration rejects production startup and uses a development identity plus unconfigured malware scanner. Phase 5 must not imply production readiness.
7. **Retention/deletion and privacy requirements are unspecified.** Define retention periods, legal hold, document deletion behavior, immutable trace retention, and personal data minimization before production.
8. **Run execution is proposed as queue-backed.** This aligns with document-processing patterns, but requires a separate worker/lease/retry implementation and operational lifecycle; it is not an existing reasoning queue.
9. **Approved exchange-rate conversion is unspecified.** Initial currency precision and rounding are now versioned for USD, EUR, GBP, INR, CAD, AUD, NZD, CHF, CNY, and JPY. Cross-currency conversion and its approved rate source/provider, rate timestamp, precision, and rollback policy remain unresolved.
10. **No production-like authorization or reviewer identity is verified.** Local demo auth cannot validate reviewer separation or trusted employee role/grade facts.
11. **Database test dialect differs.** PostgreSQL behavior for row locks, indexes, JSONB/FTS, and overlap enforcement needs PostgreSQL integration coverage; SQLite tests alone are insufficient.
12. **No external LLM is assumed.** Any later model integration requires explicit data-governance approval and must remain advisory.

## 20. Phase 5A completion boundary

This file is an architecture specification only. It proposes—but does not implement—policy lifecycle changes, append-only lifecycle events, the rebuildable effective-interval projection and fold/transaction contracts, clause/rule authoring, retrieval, fact normalization, reasoning runs, calculations, verification, APIs, UI, migrations, or optional model assistance. Phase 5B must implement and test the event/projection contracts before relying on effective-date retrieval. Existing API and UI behavior described above is based on repository source, not on this proposal.
