from uuid import uuid4


def claim_payload(**overrides):
    payload = {
        "title": "Team software renewal",
        "requester_name": "Avery Example",
        "merchant": "Contoso Tools",
        "category": "Software & SaaS",
        "amount": "125.50",
        "currency": "USD",
        "expense_date": "2026-12-01",
        "description": "Annual license",
    }
    return payload | overrides


def test_case_create_list_read_and_versioned_update(client):
    response = client.post("/api/v1/cases", json=claim_payload())
    assert response.status_code == 201
    created = response.json()["data"]
    case_id = created["id"]
    assert created["status"] == "draft"
    assert created["claim"]["amount"] == "125.50"
    assert created["case_number"].startswith("RT-")
    assert created["events"][0]["event_type"] == "case.created"

    listing = client.get("/api/v1/cases?page=1&page_size=1&sort_by=merchant")
    assert listing.status_code == 200
    assert listing.json()["meta"] == {"page": 1, "page_size": 1, "total": 1}
    assert listing.json()["data"][0]["id"] == case_id

    detail = client.get(f"/api/v1/cases/{case_id}")
    assert detail.status_code == 200

    update = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"title": "Updated renewal", "version": 1},
    )
    assert update.status_code == 200
    assert update.json()["data"]["title"] == "Updated renewal"
    assert update.json()["data"]["version"] == 2

    stale_update = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"title": "Stale edit", "version": 1},
    )
    assert stale_update.status_code == 409


def test_case_validation_rejects_negative_amount_and_extra_workspace(client):
    response = client.post(
        "/api/v1/cases",
        json=claim_payload(amount="-1", workspace_id="22222222-2222-4222-8222-222222222222"),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_case_submit_requires_a_document(client):
    created = client.post("/api/v1/cases", json=claim_payload()).json()["data"]
    response = client.post(f"/api/v1/cases/{created['id']}/submit")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "DOCUMENT_REQUIRED"


def test_case_search_filters_and_pagination_are_server_scoped(client):
    first = client.post("/api/v1/cases", json=claim_payload(merchant="Northwind Travel"))
    second = client.post("/api/v1/cases", json=claim_payload(merchant="Fabrikam Office"))
    assert first.status_code == second.status_code == 201

    page_one = client.get("/api/v1/cases?page=1&page_size=1&sort_by=merchant&sort_direction=asc")
    page_two = client.get("/api/v1/cases?page=2&page_size=1&sort_by=merchant&sort_direction=asc")
    assert page_one.json()["meta"]["total"] == 2
    assert page_one.json()["data"][0]["claim"]["merchant"] == "Fabrikam Office"
    assert page_two.json()["data"][0]["claim"]["merchant"] == "Northwind Travel"

    filtered = client.get("/api/v1/cases?search=Northwind&status=draft")
    assert filtered.json()["meta"]["total"] == 1
    assert filtered.json()["data"][0]["claim"]["merchant"] == "Northwind Travel"

    injection = client.get("/api/v1/cases?search=%27%20OR%201%3D1%20--")
    assert injection.json()["meta"]["total"] == 0


def test_unknown_case_id_does_not_leak_data(client):
    response = client.get(f"/api/v1/cases/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "The requested resource was not found."