from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from backend.app.db.models import (
    Policy,
    PolicyEffectiveInterval,
    PolicyRule,
    PolicyVersion,
    Workspace,
    WorkspaceMember,
)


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


def canonical_rule_configuration(rule=None):
    return {
        "schema_version": "policy-rule-ast/1.0",
        "rule": rule
        or {"kind": "category_restriction", "allowed_categories": ["Travel"]},
        "applicability": None,
    }


def create_draft_policy(client):
    response = client.post("/api/v1/policies", json=policy_payload())
    assert response.status_code == 201
    policy = response.json()["data"]
    return policy["id"], policy["versions"][0]["id"]


def validate_ast(client, policy_id, version_id, configuration):
    return client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/rules/validate-ast",
        json={"rule_configuration": configuration},
    )


def canonical_rule_payload(rule_code="AST-01", configuration=None, title="AST rule"):
    return {
        "rule_code": rule_code,
        "title": title,
        "description": "Canonical AST test rule",
        "rule_configuration": configuration or canonical_rule_configuration(),
        "priority": 50,
    }


def create_canonical_rule(client, policy_id, version_id, payload=None):
    return client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/rules/ast",
        json=payload or canonical_rule_payload(),
    )


def test_policy_create_publish_and_new_version_preserves_history(client):
    created = client.post("/api/v1/policies", json=policy_payload())
    assert created.status_code == 201
    policy = created.json()["data"]
    policy_id = policy["id"]
    version_one = policy["versions"][0]
    assert version_one["version_number"] == 1
    assert version_one["rules"][0]["rule_code"] == "TRAVEL-01"
    assert policy["status"] == "draft"

    submitted = client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_one['id']}/lifecycle",
        json={"action": "submit_review"},
    )
    assert submitted.status_code == 200
    published = client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_one['id']}/lifecycle",
        json={"action": "publish"},
    )
    assert published.status_code == 200
    published_policy = client.get(f"/api/v1/policies/{policy_id}").json()["data"]
    assert published_policy["versions"][0]["status"] == "published"
    lifecycle = client.get(f"/api/v1/policies/{policy_id}/lifecycle")
    assert lifecycle.status_code == 200
    assert lifecycle.json()["data"]["intervals"][0]["effective_from"] == "2026-01-01"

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


def test_policy_lifecycle_privileged_gate_and_projection_rebuild(client, database):
    policy_id, version_id = create_draft_policy(client)
    review = client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/lifecycle",
        json={"action": "submit_review"},
    )
    assert review.status_code == 200
    publish = client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/lifecycle",
        json={"action": "publish"},
    )
    assert publish.status_code == 200

    withdrawal_url = (
        f"/api/v1/policies/{policy_id}/versions/{version_id}/lifecycle"
    )
    disabled = client.post(
        withdrawal_url,
        json={
            "action": "withdraw",
            "effective_from": "2026-07-01",
            "reason": "End this schedule",
        },
    )
    assert disabled.status_code == 403
    assert disabled.json()["error"]["code"] == "POLICY_LIFECYCLE_DISABLED"

    for action_payload in (
        {
            "action": "supersede",
            "effective_from": "2026-07-01",
            "predecessor_version_id": str(uuid4()),
            "reason": "Replace this schedule",
        },
        {
            "action": "restore_schedule",
            "effective_from": "2026-07-01",
            "effective_until": "2026-12-31",
            "reason": "Restore an earlier schedule",
        },
    ):
        blocked = client.post(withdrawal_url, json=action_payload)
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "POLICY_LIFECYCLE_DISABLED"

    client.app.state.settings.policy_lifecycle_privileged_enabled = True
    withdrawn = client.post(
        withdrawal_url,
        json={
            "action": "withdraw",
            "effective_from": "2026-07-01",
            "reason": "End this schedule",
        },
    )
    assert withdrawn.status_code == 200
    lifecycle = client.get(f"/api/v1/policies/{policy_id}/lifecycle")
    interval = lifecycle.json()["data"]["intervals"][0]
    assert interval["effective_until"] == "2026-06-30"

    _, factory = database
    with factory() as session:
        session.query(PolicyEffectiveInterval).filter_by(
            policy_id=UUID(policy_id)
        ).delete()
        session.commit()
    stale = client.get(f"/api/v1/policies/{policy_id}/lifecycle")
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "POLICY_LIFECYCLE_PROJECTION_STALE"

    rebuilt = client.post(f"/api/v1/policies/{policy_id}/lifecycle/rebuild")
    assert rebuilt.status_code == 200
    assert rebuilt.json()["data"][0]["effective_until"] == "2026-06-30"


def test_policy_supersede_appends_atomic_pair_and_keeps_adjacent_dates(client):
    policy_id, predecessor_id = create_draft_policy(client)
    endpoint = f"/api/v1/policies/{policy_id}/versions/{predecessor_id}/lifecycle"
    assert client.post(endpoint, json={"action": "submit_review"}).status_code == 200
    assert client.post(endpoint, json={"action": "publish"}).status_code == 200

    successor = client.post(
        f"/api/v1/policies/{policy_id}/versions",
        json={
            "summary": "Updated policy",
            "effective_from": "2027-01-01",
            "rules": [],
        },
    )
    assert successor.status_code == 201
    successor_id = successor.json()["data"]["id"]
    successor_endpoint = (
        f"/api/v1/policies/{policy_id}/versions/{successor_id}/lifecycle"
    )
    assert client.post(
        successor_endpoint, json={"action": "submit_review"}
    ).status_code == 200
    client.app.state.settings.policy_lifecycle_privileged_enabled = True
    superseded = client.post(
        successor_endpoint,
        json={
            "action": "supersede",
            "predecessor_version_id": predecessor_id,
            "effective_from": "2027-01-01",
            "reason": "Scheduled replacement",
        },
    )
    assert superseded.status_code == 200
    assert len(superseded.json()["data"]) == 2
    first, second = superseded.json()["data"]
    assert first["event_batch_id"] == second["event_batch_id"]
    assert [first["event_sequence"], second["event_sequence"]] == [4, 5]

    intervals = client.get(
        f"/api/v1/policies/{policy_id}/lifecycle"
    ).json()["data"]["intervals"]
    by_version = {item["version_id"]: item for item in intervals}
    assert by_version[predecessor_id]["effective_until"] == "2026-12-31"
    assert by_version[successor_id]["effective_from"] == "2027-01-01"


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
    response = validate_ast(
        client,
        policy_id,
        version_id,
        canonical_rule_configuration(),
    )
    assert response.status_code == 404
    response = create_canonical_rule(
        client,
        policy_id,
        version_id,
    )
    assert response.status_code == 404


def test_ast_validation_endpoint_returns_validation_only_data_envelope(client):
    policy_id, version_id = create_draft_policy(client)

    response = validate_ast(
        client,
        policy_id,
        version_id,
        canonical_rule_configuration(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "data": {
            "state": "valid_draft",
            "findings": [],
            "publication_readiness": "not_assessed",
            "executable": False,
            "persisted": False,
        }
    }


@pytest.mark.parametrize(
    ("configuration", "state", "finding_code"),
    [
        (
            {
                **canonical_rule_configuration(),
                "schema_version": "policy-rule-ast/2.0",
            },
            "unsupported_legacy",
            "UNSUPPORTED_SCHEMA_VERSION",
        ),
        (
            canonical_rule_configuration({"kind": "arbitrary", "value": "x"}),
            "invalid",
            "UNKNOWN_RULE_KIND",
        ),
        (
            canonical_rule_configuration(
                {
                    "kind": "eligibility",
                    "condition": {
                        "kind": "comparison",
                        "field": "employee.unknown",
                        "operator": "equals",
                        "value": "x",
                    },
                }
            ),
            "invalid",
            "UNREGISTERED_FACT_FIELD",
        ),
    ],
)
def test_ast_validation_endpoint_reports_schema_findings(
    client, configuration, state, finding_code
):
    policy_id, version_id = create_draft_policy(client)

    response = validate_ast(client, policy_id, version_id, configuration)

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["state"] == state
    assert finding_code in {finding["code"] for finding in body["findings"]}
    assert body["executable"] is False
    assert body["persisted"] is False


def test_legacy_configuration_is_explicitly_unsupported_by_ast_endpoint(client):
    policy_id, version_id = create_draft_policy(client)

    response = validate_ast(
        client,
        policy_id,
        version_id,
        {"limit_amount": 100.0, "currency": "USD"},
    )

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["state"] == "unsupported_legacy"
    assert body["findings"][0]["code"] == "LEGACY_RULE_CONFIGURATION"


def test_monetary_comparison_without_currency_context_is_blocked(client):
    policy_id, version_id = create_draft_policy(client)
    configuration = canonical_rule_configuration(
        {
            "kind": "eligibility",
            "condition": {
                "kind": "comparison",
                "field": "claim.amount",
                "operator": "less_than_or_equal",
                "value": "1.001",
            },
        }
    )

    response = validate_ast(client, policy_id, version_id, configuration)

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["state"] == "blocked_missing_runtime_data"
    finding = body["findings"][0]
    assert finding["code"] == "MONETARY_CONDITION_CURRENCY_CONTEXT_REQUIRED"
    assert finding["severity"] == "blocking"
    assert "claim.currency" in finding["message"]


@pytest.mark.parametrize(
    ("currency", "limit", "finding_code"),
    [
        ("ZZZ", "10.00", "UNSUPPORTED_CURRENCY"),
        ("JPY", "10.00", "UNSUPPORTED_PRECISION"),
    ],
)
def test_monetary_rule_requires_registered_currency_and_precision(
    client, currency, limit, finding_code
):
    policy_id, version_id = create_draft_policy(client)
    configuration = canonical_rule_configuration(
        {
            "kind": "transaction_cap",
            "amount_field": "claim.amount",
            "limit": limit,
            "currency": currency,
            "operator": "less_than_or_equal",
        }
    )

    response = validate_ast(client, policy_id, version_id, configuration)

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["state"] == "invalid"
    assert finding_code in {finding["code"] for finding in body["findings"]}


@pytest.mark.parametrize(
    ("rule", "unavailable_field"),
    [
        (
            {
                "kind": "period_cap",
                "period": "monthly",
                "amount_field": "claim.amount",
                "limit": "500.00",
                "currency": "USD",
                "employee_field": "employee.employee_id",
            },
            "employee.employee_id",
        ),
        (
            {
                "kind": "approval_requirement",
                "condition": {
                    "kind": "comparison",
                    "field": "claim.category",
                    "operator": "equals",
                    "value": "Travel",
                },
                "approval_field": "approval.record_status",
                "required_status": "approved",
            },
            "approval.record_status",
        ),
    ],
)
def test_unavailable_runtime_sources_block_ast_readiness(
    client, rule, unavailable_field
):
    policy_id, version_id = create_draft_policy(client)

    response = validate_ast(
        client,
        policy_id,
        version_id,
        canonical_rule_configuration(rule),
    )

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["state"] == "blocked_missing_runtime_data"
    assert any(
        finding["code"] == "AUTHORITATIVE_FIELD_NOT_PROVIDED"
        and unavailable_field in finding["message"]
        and finding["severity"] == "blocking"
        for finding in body["findings"]
    )


def test_validation_does_not_mutate_or_persist_legacy_policy_rules(client, database):
    _, factory = database
    policy_id, version_id = create_draft_policy(client)
    before = client.get(f"/api/v1/policies/{policy_id}").json()["data"]
    original_configuration = before["versions"][0]["rules"][0]["rule_configuration"]

    response = validate_ast(
        client,
        policy_id,
        version_id,
        canonical_rule_configuration(),
    )

    assert response.status_code == 200
    after = client.get(f"/api/v1/policies/{policy_id}").json()["data"]
    assert after["versions"][0]["rules"][0]["rule_configuration"] == original_configuration
    with factory() as session:
        rules = list(session.scalars(select(PolicyRule)))
    assert len(rules) == 1
    assert rules[0].rule_configuration == original_configuration


def test_canonical_ast_rule_create_and_read_round_trip(client):
    policy_id, version_id = create_draft_policy(client)
    configuration = canonical_rule_configuration(
        {"kind": "required_evidence", "document_type": "receipt", "minimum_count": 1}
    )

    created = create_canonical_rule(
        client,
        policy_id,
        version_id,
        canonical_rule_payload(configuration=configuration),
    )

    assert created.status_code == 201
    body = created.json()["data"]
    assert body["rule_format"] == "canonical_ast"
    assert body["rule_kind"] == "required_evidence"
    assert body["rule_configuration"] == configuration
    assert body["state"] == "valid_draft"
    assert body["persisted"] is True
    assert body["publication_readiness"] == "not_assessed"
    assert body["executable"] is False

    read_back = client.get(f"/api/v1/policies/{policy_id}").json()["data"]
    version = next(item for item in read_back["versions"] if item["id"] == version_id)
    assert version["rules"][0]["rule_type"] == "required_evidence"
    assert version["ast_rules"][0]["rule_configuration"] == configuration


def test_canonical_ast_rule_update_replaces_single_authoritative_ast(client):
    policy_id, version_id = create_draft_policy(client)
    created = create_canonical_rule(client, policy_id, version_id)
    rule_id = created.json()["data"]["id"]
    replacement = canonical_rule_configuration(
        {"kind": "currency_restriction", "allowed": ["USD", "EUR"]}
    )

    updated = client.put(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/rules/ast/{rule_id}",
        json=canonical_rule_payload(
            rule_code="AST-02",
            configuration=replacement,
            title="Updated AST rule",
        ),
    )

    assert updated.status_code == 200
    body = updated.json()["data"]
    assert body["id"] == rule_id
    assert body["rule_code"] == "AST-02"
    assert body["rule_kind"] == "currency_restriction"
    assert body["rule_configuration"] == replacement

    read_back = client.get(f"/api/v1/policies/{policy_id}").json()["data"]
    version = next(item for item in read_back["versions"] if item["id"] == version_id)
    assert len(version["ast_rules"]) == 1
    assert version["ast_rules"][0]["rule_configuration"] == replacement


def test_invalid_ast_update_leaves_persisted_rule_unchanged(client):
    policy_id, version_id = create_draft_policy(client)
    created = create_canonical_rule(client, policy_id, version_id)
    rule_id = created.json()["data"]["id"]
    original = created.json()["data"]["rule_configuration"]

    response = client.put(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/rules/ast/{rule_id}",
        json=canonical_rule_payload(
            rule_code="AST-02",
            configuration={
                **canonical_rule_configuration(),
                "schema_version": "unsupported",
            },
        ),
    )

    assert response.status_code == 422
    version = next(
        item
        for item in client.get(f"/api/v1/policies/{policy_id}").json()["data"]["versions"]
        if item["id"] == version_id
    )
    assert len(version["ast_rules"]) == 1
    assert version["ast_rules"][0]["id"] == rule_id
    assert version["ast_rules"][0]["rule_configuration"] == original


@pytest.mark.parametrize(
    ("configuration", "error_code"),
    [
        (
            {
                **canonical_rule_configuration(),
                "schema_version": "policy-rule-ast/2.0",
            },
            "UNSUPPORTED_SCHEMA_VERSION",
        ),
        (
            canonical_rule_configuration({"kind": "unknown_rule"}),
            "UNKNOWN_RULE_KIND",
        ),
    ],
)
def test_canonical_ast_create_rejects_invalid_or_unsupported_configuration(
    client, configuration, error_code
):
    policy_id, version_id = create_draft_policy(client)

    response = create_canonical_rule(
        client,
        policy_id,
        version_id,
        canonical_rule_payload(configuration=configuration),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == error_code
    assert "traceback" not in response.text.lower()


def test_canonical_ast_create_rejects_legacy_configuration_without_conversion(client):
    policy_id, version_id = create_draft_policy(client)

    response = create_canonical_rule(
        client,
        policy_id,
        version_id,
        canonical_rule_payload(
            configuration={"limit_amount": 100, "currency": "USD"}
        ),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "LEGACY_RULE_CONFIGURATION"


def test_canonical_ast_write_request_rejects_legacy_discriminator_fields(client):
    policy_id, version_id = create_draft_policy(client)
    payload = canonical_rule_payload()
    payload["rule_type"] = "threshold"

    response = create_canonical_rule(client, policy_id, version_id, payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_canonical_ast_create_persists_blocked_runtime_readiness(client):
    policy_id, version_id = create_draft_policy(client)
    configuration = canonical_rule_configuration(
        {
            "kind": "period_cap",
            "period": "monthly",
            "amount_field": "claim.amount",
            "limit": "500.00",
            "currency": "USD",
            "employee_field": "employee.employee_id",
        }
    )

    response = create_canonical_rule(
        client,
        policy_id,
        version_id,
        canonical_rule_payload(configuration=configuration),
    )

    assert response.status_code == 201
    body = response.json()["data"]
    assert body["state"] == "blocked_missing_runtime_data"
    assert body["persisted"] is True
    assert body["executable"] is False
    assert body["findings"][0]["code"] == "AUTHORITATIVE_FIELD_NOT_PROVIDED"


def test_duplicate_rule_code_is_rejected_across_legacy_and_ast_rules(client):
    policy_id, version_id = create_draft_policy(client)

    response = create_canonical_rule(
        client,
        policy_id,
        version_id,
        canonical_rule_payload(rule_code="TRAVEL-01"),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_RULE_CODE"


def test_canonical_ast_routes_hide_nonexistent_or_cross_workspace_resources(client):
    missing_policy = uuid4()
    missing_version = uuid4()
    response = create_canonical_rule(
        client,
        missing_policy,
        missing_version,
    )
    assert response.status_code == 404

    policy_id, _ = create_draft_policy(client)
    response = create_canonical_rule(
        client,
        policy_id,
        uuid4(),
    )
    assert response.status_code == 404


def test_canonical_ast_create_and_update_reject_published_versions(client):
    policy_id, version_id = create_draft_policy(client)
    created = create_canonical_rule(client, policy_id, version_id)
    rule_id = created.json()["data"]["id"]
    reviewed = client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/lifecycle",
        json={"action": "submit_review"},
    )
    assert reviewed.status_code == 200
    published = client.post(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/lifecycle",
        json={"action": "publish"},
    )
    assert published.status_code == 200

    create_response = create_canonical_rule(client, policy_id, version_id)
    update_response = client.put(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/rules/ast/{rule_id}",
        json=canonical_rule_payload(title="Attempted published update"),
    )

    assert create_response.status_code == 409
    assert update_response.status_code == 409
    assert update_response.json()["error"]["code"] == "POLICY_VERSION_NOT_DRAFT"


def test_canonical_ast_endpoint_cannot_update_a_legacy_rule(client):
    policy_id, version_id = create_draft_policy(client)
    policy = client.get(f"/api/v1/policies/{policy_id}").json()["data"]
    legacy_rule_id = policy["versions"][0]["rules"][0]["id"]

    response = client.put(
        f"/api/v1/policies/{policy_id}/versions/{version_id}/rules/ast/{legacy_rule_id}",
        json=canonical_rule_payload(),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "LEGACY_RULE_NOT_CANONICAL"


def test_ast_validation_endpoint_requires_policy_write_permission(client, database):
    _, factory = database
    policy_id, version_id = create_draft_policy(client)
    with factory() as session:
        member = session.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.external_subject_id == "local-development-admin"
            )
        )
        member.role = "reviewer"
        session.commit()

    response = validate_ast(
        client,
        policy_id,
        version_id,
        canonical_rule_configuration(),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"