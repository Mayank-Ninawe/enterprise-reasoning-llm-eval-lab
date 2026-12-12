"""Create and verify the isolated RuleTrace Phase 5B synthetic demo.

Run from the repository root with ``.venv\\Scripts\\python.exe
scripts\\run_synthetic_demo.py`` while the local API and reasoning worker are
running. The script uses the local API and the supported document worker.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fitz
from sqlalchemy import select
from sqlalchemy.engine import make_url

from backend.app.core.config import get_settings
from backend.app.db.models import DocumentProcessingJob, PolicyRuleClause, ReasoningRun
from backend.app.db.session import build_session_factory
from backend.app.services.reasoning.snapshot import snapshot_hash

BASE_URL = "http://127.0.0.1:8001/api/v1"
POLICY_NAME = "SYNTHETIC DEMO ONLY - RuleTrace Phase 5B"
CASE_TITLE = "SYNTHETIC DEMO ONLY - Coffee receipt Phase 5B Verified"
CATEGORY = "SYNTHETIC_DEMO_PHASE_5B"
EXPENSE_DATE = "2026-06-15"
POLICY_EFFECTIVE_FROM = "2026-01-01"
CLAUSE_TEXT = (
    "SYNTHETIC DEMO CLAUSE: Demo reimbursement is eligible up to USD 80.00."
)
POLICY_FILENAME = "SYNTHETIC-DEMO-ONLY-POLICY.pdf"
RECEIPT_FILENAME = "SYNTHETIC-DEMO-ONLY-RECEIPT.pdf"
IDEMPOTENCY_KEY = "ruletrace-synthetic-demo-phase5b-v2"
WORKER_PENDING_STATUSES = ("queued", "processing", "retry_wait")


class DemoError(RuntimeError):
    pass


class Api:
    def request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        *,
        headers: dict[str, str] | None = None,
    ) -> dict:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request_headers = {"Accept": "application/json"}
        if body is not None:
            request_headers["Content-Type"] = "application/json"
        request_headers.update(headers or {})
        request = Request(
            f"{BASE_URL}{path}",
            data=body,
            headers=request_headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=15) as response:
                return json.loads(response.read())
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise DemoError(
                f"API {method} {path} returned HTTP {error.code}: {detail}"
            ) from error
        except (URLError, TimeoutError) as error:
            raise DemoError(
                f"Could not reach the local RuleTrace API at {BASE_URL}: {error}"
            ) from error

    def upload(self, path: str, file_path: Path) -> dict:
        boundary = f"----RuleTraceSyntheticDemo{uuid4().hex}"
        content = file_path.read_bytes()
        parts = [
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
                "Content-Type: application/pdf\r\n\r\n"
            ).encode("ascii"),
            content,
            (
                f"\r\n--{boundary}\r\n"
                'Content-Disposition: form-data; name="category"\r\n\r\n'
                "other\r\n"
                f"--{boundary}--\r\n"
            ).encode("ascii"),
        ]
        request = Request(
            f"{BASE_URL}{path}",
            data=b"".join(parts),
            headers={
                "Accept": "application/json",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=30) as response:
                return json.loads(response.read())
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise DemoError(
                f"Upload {file_path.name} returned HTTP {error.code}: {detail}"
            ) from error
        except (URLError, TimeoutError) as error:
            raise DemoError(f"Could not upload {file_path.name}: {error}") from error

    def download(self, path: str) -> bytes:
        request = Request(f"{BASE_URL}{path}", headers={"Accept": "application/pdf"})
        try:
            with urlopen(request, timeout=30) as response:
                return response.read()
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise DemoError(
                f"Download {path} returned HTTP {error.code}: {detail}"
            ) from error
        except (URLError, TimeoutError) as error:
            raise DemoError(f"Could not download {path}: {error}") from error


def _assert_local_demo_runtime() -> None:
    settings = get_settings()
    url = make_url(settings.database_url.get_secret_value())
    if (
        settings.app_env != "development"
        or not settings.demo_mode
        or url.host not in {"127.0.0.1", "localhost"}
        or url.database != "ruletrace"
    ):
        raise DemoError(
            "Refusing setup: expected the local development demo database "
            "named 'ruletrace'."
        )
    try:
        settings.upload_dir.resolve().relative_to(ROOT)
    except ValueError as error:
        raise DemoError(
            "Refusing setup: configured document storage is outside the project."
        ) from error


def _active_document_ids() -> set[str]:
    settings = get_settings()
    engine, factory = build_session_factory(settings)
    try:
        with factory() as session:
            return {
                str(document_id)
                for document_id in session.scalars(
                    select(DocumentProcessingJob.document_id).where(
                        DocumentProcessingJob.status.in_(WORKER_PENDING_STATUSES)
                    )
                )
            }
    finally:
        engine.dispose()


def _assert_no_foreign_document_jobs(allowed_document_ids: set[str]) -> None:
    foreign = _active_document_ids() - allowed_document_ids
    if foreign:
        raise DemoError(
            "Refusing to run the document worker because unrelated document "
            f"jobs are queued or active: {', '.join(sorted(foreign))}"
        )


def _assert_no_foreign_reasoning_runs(allowed_case_id: UUID) -> None:
    settings = get_settings()
    engine, factory = build_session_factory(settings)
    try:
        with factory() as session:
            foreign = list(session.scalars(
                select(ReasoningRun.id).where(
                    ReasoningRun.status.in_(("queued", "running")),
                    ReasoningRun.case_id != allowed_case_id,
                )
            ))
    finally:
        engine.dispose()
    if foreign:
        raise DemoError(
            "Refusing to submit a reasoning run while unrelated reasoning "
            f"runs are queued or active: {', '.join(str(item) for item in foreign)}"
        )


def _make_pdf(path: Path, title: str, lines: tuple[str, ...]) -> None:
    if path.exists():
        return
    document = fitz.open()
    try:
        page = document.new_page()
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + 22 * index), line, fontname="helv", fontsize=11)
        document.set_metadata({
            "title": title,
            "author": "RuleTrace local synthetic demo",
            "subject": "Synthetic test data; not real company policy or transaction",
            "keywords": "SYNTHETIC DEMO ONLY",
            "creator": "RuleTrace local synthetic demo",
            "producer": "RuleTrace local synthetic demo",
            "creationDate": "D:20260101000000Z",
            "modDate": "D:20260101000000Z",
        })
        document.save(path, garbage=4, deflate=True)
    finally:
        document.close()


def _documents(api: Api, endpoint: str) -> list[dict]:
    return api.request("GET", endpoint)["data"]


def _ensure_document(
    api: Api,
    *,
    endpoint: str,
    upload_endpoint: str,
    file_path: Path,
    allowed_document_ids: set[str],
    reusable_text_markers: tuple[str, ...] = (),
) -> tuple[dict, str]:
    expected_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
    named = [
        item for item in _documents(api, endpoint)
        if item["safe_display_filename"] == file_path.name
    ]
    if len(named) > 1:
        raise DemoError(f"Multiple synthetic documents use {file_path.name}.")
    if named:
        document = named[0]
        if document["sha256_hash"] != expected_hash:
            if not reusable_text_markers:
                raise DemoError(
                    f"Existing {file_path.name} has different content; refusing to reuse it."
                )
            stored_bytes = api.download(f"/documents/{document['id']}/download")
            try:
                with fitz.open(stream=stored_bytes, filetype="pdf") as existing_pdf:
                    stored_text = "\n".join(
                        page.get_text("text") for page in existing_pdf
                    )
            except (fitz.FileDataError, ValueError) as error:
                raise DemoError(
                    f"Existing {file_path.name} is not a readable PDF."
                ) from error
            if not all(marker in stored_text for marker in reusable_text_markers):
                raise DemoError(
                    f"Existing {file_path.name} does not contain the expected synthetic text."
                )
            file_path.write_bytes(stored_bytes)
            expected_hash = hashlib.sha256(stored_bytes).hexdigest()
            if document["sha256_hash"] != expected_hash:
                raise DemoError(
                    f"Stored checksum mismatch for existing {file_path.name}."
                )
        return document, expected_hash

    _assert_no_foreign_document_jobs(allowed_document_ids)
    response = api.upload(upload_endpoint, file_path)["data"]
    if response["sha256_hash"] != expected_hash:
        raise DemoError(f"Uploaded content checksum mismatch for {file_path.name}.")
    return response, expected_hash


def _wait_for_document(api: Api, document_id: str, demo_document_ids: set[str]) -> dict:
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        status = api.request("GET", f"/documents/{document_id}/processing")["data"]
        if status["status"] in {"succeeded", "partial"}:
            return status
        if status["status"] == "failed":
            raise DemoError(
                f"Synthetic document processing failed: {status.get('error_code')}."
            )
        if status["status"] == "queued":
            _assert_no_foreign_document_jobs(demo_document_ids)
            result = subprocess.run(
                [sys.executable, "-m", "backend.worker", "--once"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            if result.returncode:
                raise DemoError(
                    "The supported document worker failed: "
                    f"{result.stderr.strip() or result.stdout.strip()}"
                )
        time.sleep(1)
    raise DemoError(f"Timed out waiting for document {document_id} processing.")


def _policy_record(api: Api) -> dict | None:
    query = urlencode({"search": POLICY_NAME, "category": CATEGORY})
    policies = api.request("GET", f"/policies?{query}")["data"]
    matches = [item for item in policies if item["name"] == POLICY_NAME]
    if len(matches) > 1:
        raise DemoError("More than one policy matches the synthetic demo label.")
    return matches[0] if matches else None


def _case_record(api: Api) -> dict | None:
    query = urlencode({"page": 1, "page_size": 100, "search": CASE_TITLE})
    cases = api.request("GET", f"/cases?{query}")["data"]
    matches = [item for item in cases if item["title"] == CASE_TITLE]
    if len(matches) > 1:
        raise DemoError("More than one case matches the synthetic demo label.")
    return matches[0] if matches else None


def _ensure_policy(
    api: Api, known_demo_document_ids: set[str]
) -> tuple[dict, dict]:
    policy = _policy_record(api)
    if policy is None:
        policy = api.request("POST", "/policies", {
            "name": POLICY_NAME,
            "category": CATEGORY,
            "summary": (
                "SYNTHETIC DEMO ONLY. Invented reimbursement rule for local "
                "Phase 5B validation; not a real company policy."
            ),
            "effective_from": POLICY_EFFECTIVE_FROM,
            "rules": [],
        })["data"]
    if policy["category"] != CATEGORY or len(policy["versions"]) != 1:
        raise DemoError("Existing synthetic policy has an unexpected category or version set.")
    version = policy["versions"][0]
    if version["effective_from"] != POLICY_EFFECTIVE_FROM:
        raise DemoError("Existing synthetic policy has an unexpected effective date.")

    source_path = ROOT / "artifacts" / "synthetic_demo" / POLICY_FILENAME
    document, _ = _ensure_document(
        api,
        endpoint=f"/policies/{policy['id']}/versions/{version['id']}/documents",
        upload_endpoint=(
            f"/policies/{policy['id']}/versions/{version['id']}/documents"
        ),
        file_path=source_path,
        allowed_document_ids=known_demo_document_ids,
        reusable_text_markers=(
            "SYNTHETIC DEMO ONLY - NOT REAL COMPANY POLICY",
            CLAUSE_TEXT,
        ),
    )
    document_id = str(document["id"])
    known_demo_document_ids.add(document_id)
    processing = _wait_for_document(api, document_id, known_demo_document_ids)
    if processing["status"] not in {"succeeded", "partial"}:
        raise DemoError("Synthetic policy source extraction is not ready.")

    ast = {
        "schema_version": "policy-rule-ast/1.0",
        "rule": {
            "kind": "transaction_cap",
            "amount_field": "receipt.total_amount",
            "limit": "80.00",
            "currency": "USD",
            "operator": "less_than_or_equal",
        },
        "applicability": None,
    }
    rule_code = "SYNTHETIC_DEMO_RECEIPT_CAP"
    matching_rules = [item for item in version["ast_rules"] if item["rule_code"] == rule_code]
    if len(matching_rules) > 1:
        raise DemoError("Synthetic policy has duplicate canonical demo rules.")
    if matching_rules:
        rule = matching_rules[0]
        if rule["rule_configuration"] != ast:
            raise DemoError("Existing synthetic canonical rule differs from this demo.")
    else:
        rule = api.request(
            "POST",
            f"/policies/{policy['id']}/versions/{version['id']}/rules/ast",
            {
                "rule_code": rule_code,
                "title": "Synthetic demo receipt cap",
                "description": "Synthetic example only; not a company reimbursement rule.",
                "rule_configuration": ast,
                "priority": 10,
            },
        )["data"]
        if rule["rule_format"] != "canonical_ast" or rule["state"] != "valid_draft":
            raise DemoError("Canonical synthetic rule did not validate as a draft.")

    clauses_endpoint = (
        f"/policies/{policy['id']}/versions/{version['id']}/clauses"
    )
    clauses = _documents(api, clauses_endpoint)
    matching_clauses = [
        item for item in clauses if item["clause_code"] == "SYNTHETIC_DEMO_CAP"
    ]
    if len(matching_clauses) > 1:
        raise DemoError("Synthetic policy has duplicate demo clauses.")
    if matching_clauses:
        clause = matching_clauses[0]
        if (
            clause["source_document_id"] != document_id
            or clause["excerpt"] != CLAUSE_TEXT
        ):
            raise DemoError("Existing synthetic clause has different source provenance.")
    else:
        clause = api.request("POST", clauses_endpoint, {
            "clause_code": "SYNTHETIC_DEMO_CAP",
            "title": "Synthetic demo receipt limit",
            "source_document_id": document_id,
            "page_number": 1,
            "excerpt": CLAUSE_TEXT,
        })["data"]
    link_exists = False
    if version["status"] != "draft":
        settings = get_settings()
        engine, factory = build_session_factory(settings)
        try:
            with factory() as session:
                link_exists = session.scalar(
                    select(PolicyRuleClause).where(
                        PolicyRuleClause.workspace_id == UUID(settings.dev_workspace_id),
                        PolicyRuleClause.policy_version_id == UUID(version["id"]),
                        PolicyRuleClause.rule_id == UUID(rule["id"]),
                        PolicyRuleClause.clause_id == UUID(clause["id"]),
                        PolicyRuleClause.link_role == "supporting",
                    )
                ) is not None
        finally:
            engine.dispose()
        if not link_exists:
            raise DemoError("Published synthetic rule is missing its clause link.")
    else:
        api.request(
            "POST",
            f"/policies/{policy['id']}/versions/{version['id']}/rule-clauses",
            {
                "rule_id": rule["id"],
                "clause_id": clause["id"],
                "link_role": "supporting",
            },
        )

    if version["status"] == "draft":
        api.request(
            "POST",
            f"/policies/{policy['id']}/versions/{version['id']}/lifecycle",
            {"action": "submit_review"},
        )
        version["status"] = "review"
    if version["status"] == "review":
        api.request(
            "POST",
            f"/policies/{policy['id']}/versions/{version['id']}/lifecycle",
            {"action": "publish"},
        )
        version["status"] = "published"
    if version["status"] != "published":
        raise DemoError(f"Synthetic policy version is unexpectedly {version['status']}.")

    lifecycle = api.request("GET", f"/policies/{policy['id']}/lifecycle")["data"]
    intervals = [
        item for item in lifecycle["intervals"]
        if item["version_id"] == version["id"]
        and item["effective_from"] <= EXPENSE_DATE
        and (item["effective_until"] is None or EXPENSE_DATE <= item["effective_until"])
    ]
    if len(intervals) != 1 or not lifecycle["events"]:
        raise DemoError("Published synthetic policy has no unique verified effective interval.")
    policy = _policy_record(api)
    version = next(item for item in policy["versions"] if item["id"] == version["id"])
    return policy, version


def _ensure_case(
    api: Api, known_demo_document_ids: set[str]
) -> tuple[dict, str]:
    case = _case_record(api)
    expected_claim = {
        "requester_name": "Synthetic Demo Employee",
        "merchant": "Synthetic Coffee Lab",
        "category": CATEGORY,
        "amount": "64.80",
        "currency": "USD",
        "expense_date": EXPENSE_DATE,
        "description": "SYNTHETIC DEMO ONLY - local test transaction.",
    }
    if case is None:
        case = api.request("POST", "/cases", {
            "title": CASE_TITLE,
            **expected_claim,
        })["data"]
    else:
        detail = api.request("GET", f"/cases/{case['id']}")["data"]
        for field, value in expected_claim.items():
            if str(detail["claim"].get(field)) != value:
                raise DemoError(f"Existing synthetic case has unexpected {field}.")
        if detail["status"] not in {"draft", "submitted", "awaiting_analysis"}:
            raise DemoError("Existing synthetic case is in an unsupported state.")

    receipt_path = ROOT / "artifacts" / "synthetic_demo" / RECEIPT_FILENAME
    docs_endpoint = f"/cases/{case['id']}/documents"
    current_docs = _documents(api, docs_endpoint)
    allowed_document_ids = {str(item["id"]) for item in current_docs}
    known_demo_document_ids.update(allowed_document_ids)
    document, _ = _ensure_document(
        api,
        endpoint=docs_endpoint,
        upload_endpoint=docs_endpoint,
        file_path=receipt_path,
        allowed_document_ids=known_demo_document_ids,
    )
    document_id = str(document["id"])
    known_demo_document_ids.add(document_id)
    processing = _wait_for_document(api, document_id, known_demo_document_ids)
    if processing["status"] not in {"succeeded", "partial"}:
        raise DemoError("Synthetic receipt extraction is not ready.")

    detail = api.request("GET", f"/cases/{case['id']}")["data"]
    if detail["status"] == "draft":
        detail = api.request("POST", f"/cases/{case['id']}/submit")["data"]
    return detail, document_id


def _wait_for_reasoning_run(api: Api, case_id: str, run_id: str) -> dict:
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        result = api.request(
            "GET", f"/cases/{case_id}/reasoning-runs/{run_id}"
        )["data"]
        if result["status"] in {"completed", "failed"}:
            if result["status"] == "failed":
                raise DemoError(
                    f"Synthetic reasoning run failed: {result.get('reason_codes')}."
                )
            return result
        time.sleep(1)
    raise DemoError(f"Timed out waiting for reasoning run {run_id}.")


def main() -> int:
    _assert_local_demo_runtime()
    api = Api()
    api.request("GET", "/health")

    output_dir = ROOT / "artifacts" / "synthetic_demo"
    output_dir.mkdir(parents=True, exist_ok=True)
    policy_path = output_dir / POLICY_FILENAME
    receipt_path = output_dir / RECEIPT_FILENAME
    _make_pdf(
        policy_path,
        POLICY_NAME,
        (
            "SYNTHETIC DEMO ONLY - NOT REAL COMPANY POLICY",
            CLAUSE_TEXT,
        ),
    )
    _make_pdf(
        receipt_path,
        "SYNTHETIC DEMO ONLY - NOT A REAL TRANSACTION",
        (
            "Receipt",
            "Merchant: Synthetic Coffee Lab",
            "Date: 2026-06-15",
            "Subtotal: USD 60.00",
            "Tax: USD 4.80",
            "Tip: USD 0.00",
            "Total: USD 64.80",
            "Currency: USD",
            "SYNTHETIC DEMO ONLY - NOT A REAL TRANSACTION",
        ),
    )

    known_demo_document_ids: set[str] = set()
    existing_policy = _policy_record(api)
    if existing_policy:
        policy_version_id = existing_policy["versions"][0]["id"]
        known_demo_document_ids.update(
            str(item["id"])
            for item in _documents(
                api,
                f"/policies/{existing_policy['id']}/versions/{policy_version_id}/documents",
            )
        )
    existing_case = _case_record(api)
    if existing_case:
        known_demo_document_ids.update(
            str(item["id"])
            for item in _documents(api, f"/cases/{existing_case['id']}/documents")
        )
    _assert_no_foreign_document_jobs(known_demo_document_ids)

    policy, version = _ensure_policy(api, known_demo_document_ids)
    policy_source_docs = _documents(
        api, f"/policies/{policy['id']}/versions/{version['id']}/documents"
    )
    policy_source = next(
        item for item in policy_source_docs
        if item["safe_display_filename"] == POLICY_FILENAME
    )
    case, receipt_id = _ensure_case(api, known_demo_document_ids)
    _assert_no_foreign_reasoning_runs(UUID(case["id"]))

    candidates = api.request(
        "POST", f"/cases/{case['id']}/policy-candidates"
    )["data"]["candidates"]
    if len(candidates) != 1:
        raise DemoError(
            f"Expected exactly one synthetic policy candidate; found {len(candidates)}."
        )
    candidate = candidates[0]
    if candidate["policy_id"] != policy["id"] or candidate["version_id"] != version["id"]:
        raise DemoError("Unique policy candidate did not resolve to the synthetic policy.")
    if not any(item["document_id"] == policy_source["id"] for item in candidate["clauses"]):
        raise DemoError("Policy candidate clause does not cite the synthetic source document.")

    run_response = api.request(
        "POST",
        f"/cases/{case['id']}/reasoning-runs",
        {"expected_case_version": case["version"]},
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )["data"]
    run_id = str(run_response["run_id"])
    run = _wait_for_reasoning_run(api, str(case["id"]), run_id)
    if run["verification_state"] != "passed" or run["outcome"] != "eligible":
        raise DemoError(
            "Expected an independently verified eligible result; got "
            f"{run['outcome']} / {run['verification_state']} ({run['reason_codes']})."
        )

    trace_endpoint = f"/cases/{case['id']}/reasoning-runs/{run_id}/trace"
    trace = api.request("GET", trace_endpoint)["data"]
    if trace != api.request("GET", trace_endpoint)["data"]:
        raise DemoError("Reasoning trace changed between reads.")
    if trace["outcome"]["outcome"] != "eligible":
        raise DemoError("Immutable trace does not contain the expected final outcome.")
    if len(trace["policy_candidates"]) != 1:
        raise DemoError("Trace does not contain unique synthetic policy selection.")

    policy_rules = trace["policy_rules"]
    policy_clauses = trace["policy_clauses"]
    rule_results = trace["rule_results"]
    calculations = trace["calculations"]
    if (
        len(policy_rules) != 1
        or policy_rules[0]["rule_format"] != "canonical_ast"
        or len(policy_clauses) != 1
        or policy_clauses[0]["source_document_id"] != policy_source["id"]
        or not rule_results
        or not all(item["clause_ids"] for item in rule_results)
        or len(calculations) != 1
        or calculations[0]["status"] != "calculated"
        or calculations[0]["quantized_result"] != "64.80"
    ):
        raise DemoError("Trace is missing canonical rule, clause, or Decimal provenance.")

    receipt_facts = [
        item for item in trace["facts"]
        if item["source_type"] == "document" and item["document_id"] == receipt_id
    ]
    if not receipt_facts or any(
        item["evidence_verification_status"] != "unverified"
        or not item["source_quote"]
        or item["page_number"] is None
        for item in receipt_facts
    ):
        raise DemoError("Receipt facts lost source references or were marked verified.")

    verifier = trace["verifier"]
    if verifier["state"] != "passed" or any(
        item["status"] != "passed" for item in verifier["checks"]
    ):
        raise DemoError("Independent verifier did not pass every trace check.")

    settings = get_settings()
    engine, factory = build_session_factory(settings)
    try:
        with factory() as session:
            persisted = session.scalar(
                select(ReasoningRun).where(ReasoningRun.id == UUID(run_id))
            )
            if (
                persisted is None
                or persisted.snapshot_json != trace
                or persisted.snapshot_hash != snapshot_hash(trace)
            ):
                raise DemoError("Persisted reasoning trace/hash failed immutability checks.")
    finally:
        engine.dispose()

    trace_path = output_dir / "trace.json"
    trace_path.write_text(
        json.dumps(trace, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "label": "SYNTHETIC DEMO ONLY - not real company policy or transaction",
        "policy_id": policy["id"],
        "policy_version_id": version["id"],
        "policy_source_document_id": policy_source["id"],
        "receipt_document_id": receipt_id,
        "case_id": case["id"],
        "reasoning_run_id": run_id,
        "outcome": run["outcome"],
        "verification_state": verifier["state"],
        "decimal_reconciliation": calculations[0]["quantized_result"],
        "verifier_checks": [item["code"] for item in verifier["checks"]],
        "trace_file": str(trace_path),
    }, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DemoError as error:
        print(f"Synthetic demo setup failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
