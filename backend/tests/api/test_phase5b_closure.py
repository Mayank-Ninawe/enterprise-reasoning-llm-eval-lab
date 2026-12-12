from uuid import uuid4

from backend.app.db.models import Workspace, WorkspaceMember


def create_draft_policy(client):
    response = client.post("/api/v1/policies", json={
        "name": "Closure policy",
        "category": "Travel",
        "summary": "Closure test",
        "effective_from": "2026-01-01",
        "rules": [],
    })
    assert response.status_code == 201
    policy = response.json()["data"]
    return policy["id"], policy["versions"][0]["id"]


def test_clause_rejects_foreign_or_missing_source_document(client):
    policy_id, version_id = create_draft_policy(client)
    response = client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/clauses",
        json={
            "clause_code": "C1",
            "source_document_id": str(uuid4()),
            "page_number": 1,
            "excerpt": "Exact receipt limit",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_POLICY_SOURCE_DOCUMENT"


def test_reasoning_run_requires_idempotency_and_submitted_case(client):
    case = client.post("/api/v1/cases", json={
        "title": "Closure case",
        "requester_name": "Test Requester",
        "merchant": "Test Merchant",
        "category": "Travel",
        "amount": "100.00",
        "currency": "USD",
        "expense_date": "2026-06-01",
    })
    assert case.status_code == 201
    case_id = case.json()["data"]["id"]
    missing_key = client.post(
        f"/api/v1/cases/{case_id}/reasoning-runs",
        json={"expected_case_version": 1},
    )
    assert missing_key.status_code == 422
    assert missing_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"

    draft = client.post(
        f"/api/v1/cases/{case_id}/reasoning-runs",
        headers={"Idempotency-Key": "closure-key"},
        json={"expected_case_version": 1},
    )
    assert draft.status_code == 409
    assert draft.json()["error"]["code"] == "CASE_NOT_SUBMITTED"


def test_cross_workspace_reasoning_run_and_trace_are_not_found(client, database):
    _, factory = database
    foreign_workspace = uuid4()
    with factory() as session:
        session.add(Workspace(
            id=foreign_workspace,
            name="Foreign workspace",
            slug=f"foreign-{foreign_workspace}",
        ))
        session.flush()
        session.add(WorkspaceMember(
            workspace_id=foreign_workspace,
            external_subject_id="foreign-user",
            role="owner",
            status="active",
        ))
        session.commit()
    foreign_case_id = uuid4()
    foreign_run_id = uuid4()
    assert client.get(
        f"/api/v1/cases/{foreign_case_id}/reasoning-runs/{foreign_run_id}"
    ).status_code == 404
    assert client.get(
        f"/api/v1/cases/{foreign_case_id}/reasoning-runs/{foreign_run_id}/trace"
    ).status_code == 404
