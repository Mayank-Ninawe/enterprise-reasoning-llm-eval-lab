


def create_case(client):
    response = client.post(
        "/api/v1/cases",
        json={
            "title": "Receipt review",
            "requester_name": "Test Requester",
            "merchant": "Contoso",
            "category": "Travel",
            "amount": "49.95",
            "currency": "USD",
            "expense_date": "2026-12-01",
        },
    )
    assert response.status_code == 201
    return response.json()["data"]["id"]


def upload_pdf(client, case_id, filename="receipt.pdf", content=b"%PDF-1.7 test receipt", content_type="application/pdf"):
    return client.post(
        f"/api/v1/cases/{case_id}/documents",
        files={"file": (filename, content, content_type)},
        data={"category": "invoice_receipt"},
    )


def test_document_upload_download_and_soft_delete(client):
    case_id = create_case(client)
    uploaded = upload_pdf(client, case_id)
    assert uploaded.status_code == 201
    metadata = uploaded.json()["data"]
    assert metadata["malware_scan_status"] == "not_scanned"
    assert metadata["storage_status"] == "stored"

    download = client.get(f"/api/v1/documents/{metadata['id']}/download")
    assert download.status_code == 200
    assert download.content == b"%PDF-1.7 test receipt"
    assert download.headers["content-type"] == "application/octet-stream"
    assert "attachment" in download.headers["content-disposition"].lower()
    assert download.headers["x-content-type-options"] == "nosniff"

    listing = client.get(f"/api/v1/cases/{case_id}/documents")
    assert listing.status_code == 200
    assert len(listing.json()["data"]) == 1

    deleted = client.delete(f"/api/v1/documents/{metadata['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/documents/{metadata['id']}").status_code == 404


def test_upload_rejects_spoofed_content_and_path_filenames(client):
    case_id = create_case(client)
    spoofed = upload_pdf(client, case_id, content=b"not a PDF")
    traversal = upload_pdf(client, case_id, filename="..\\outside.pdf")
    unsupported = upload_pdf(client, case_id, filename="payload.exe", content=b"MZ")
    assert spoofed.status_code == 400
    assert traversal.status_code == 400
    assert unsupported.status_code == 400


def test_duplicate_document_is_rejected(client):
    case_id = create_case(client)
    assert upload_pdf(client, case_id).status_code == 201
    duplicate = upload_pdf(client, case_id, filename="renamed.pdf")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "DUPLICATE_DOCUMENT"


def test_declared_mime_mismatch_is_rejected(client):
    case_id = create_case(client)
    response = upload_pdf(client, case_id, content_type="image/png")
    assert response.status_code == 400