from datetime import date
from uuid import uuid4

from backend.app.db.models import Policy, PolicyVersion, Workspace, WorkspaceMember


def policy_payload():
    return {
        "name": "Travel reimbursement",
        "category": "Travel",
        "summary": "Initial policy version",
        "effective_from": "2026-01-01",
        "rules": [
            {
                "rule_code": "TRAVEL-01",
                "title": "Receipt required",
                "description": "A receipt is required.",
                "rule_type": "required_evidence",
                "rule_configuration": {"required_evidence": ["itemized receipt"]},
            }
        ],
    }


def test_policy_create_publish_and_new_version_preserves_history(client):
    created = client.post("/api/v1/policies", json=policy_payload())
    assert created.status_code == 201
    policy = created.json()["data"]
    policy_id = policy["id"]
    version_one = policy["versions"][0]
    assert version_one["version_number"] == 1
    assert version_one["rules"][0]["rule_code"] == "TRAVEL-01"
    assert policy["status"] == "draft"

    published = client.patch(
        f"/api/v1/policies/{policy_id}",
        json={"status": "published"},
    )
    assert published.status_code == 200
    assert published.json()["data"]["versions"][0]["status"] == "published"

    immutable = client.patch(
        f"/api/v1/policies/{policy_id}",
        json={"name": "Changed historical policy"},
    )
    assert immutable.status_code == 409

    next_version = client.post(
        f"/api/v1/policies/{policy_id}/versions",
        json={
            "summary": "Updated receipt threshold",
            "effective_from": "2027-01-01",
            "rules": [],
        },
    )
    assert next_version.status_code == 201
    assert next_version.json()["data"]["version_number"] == 2
    versions = client.get(f"/api/v1/policies/{policy_id}/versions").json()["data"]
    assert [version["version_number"] for version in versions] == [2, 1]
    assert versions[1]["status"] == "published"
    assert versions[1]["rules"][0]["rule_code"] == "TRAVEL-01"


def test_policy_rules_reject_unsupported_configuration(client):
    payload = policy_payload()
    payload["rules"][0]["rule_configuration"] = {"python_expression": "__import__('os')"}
    response = client.post("/api/v1/policies", json=payload)
    assert response.status_code == 422


def test_policy_is_workspace_scoped(client, database):
    _, factory = database
    workspace_id = uuid4()
    policy_id = uuid4()
    version_id = uuid4()
    with factory() as session:
        session.add(Workspace(id=workspace_id, name="Private", slug=f"policy-{workspace_id}"))
        session.flush()
        session.add(
            WorkspaceMember(
                workspace_id=workspace_id,
                external_subject_id="foreign-user",
                role="owner",
            )
        )
        session.flush()
        policy = Policy(
                id=policy_id,
                workspace_id=workspace_id,
                name="Private policy",
                category="Travel",
                status="draft",
                created_by="foreign-user",
            )
        session.add(policy)
        session.flush()
        session.add(
            PolicyVersion(
                id=version_id,
                workspace_id=workspace_id,
                policy_id=policy_id,
                version_number=1,
                effective_from=date(2026, 1, 1),
                summary="private policy version",
                status="draft",
                created_by="foreign-user",
            )
        )
        session.commit()
    assert client.get(f"/api/v1/policies/{policy_id}").status_code == 404