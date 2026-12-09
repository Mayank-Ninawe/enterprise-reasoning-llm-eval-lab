def _claim_payload():
    return {
        "title": "PostgreSQL persistence check",
        "requester_name": "Integration User",
        "merchant": "Contoso",
        "category": "Travel",
        "amount": "123.45",
        "currency": "USD",
        "expense_date": "2026-12-01",
    }


def test_postgres_case_claim_persists(postgres_client):
    client, _workspace_id = postgres_client
    created = client.post("/api/v1/cases", json=_claim_payload())
    assert created.status_code == 201
    case = created.json()["data"]
    fetched = client.get(f"/api/v1/cases/{case['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["data"]["claim"]["amount"] == "123.45"


def test_postgres_document_bytes_and_metadata_persist(postgres_client):
    client, _workspace_id = postgres_client
    created = client.post("/api/v1/cases", json=_claim_payload()).json()["data"]
    upload = client.post(
        f"/api/v1/cases/{created['id']}/documents",
        files={"file": ("receipt.pdf", b"%PDF-1.7 integration", "application/pdf")},
        data={"category": "invoice_receipt"},
    )
    assert upload.status_code == 201
    document = upload.json()["data"]
    assert client.get(f"/api/v1/documents/{document['id']}/download").content == b"%PDF-1.7 integration"
    assert document["malware_scan_status"] == "not_scanned"