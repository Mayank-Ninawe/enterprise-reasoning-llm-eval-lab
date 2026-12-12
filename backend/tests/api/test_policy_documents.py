def test_policy_version_document_upload_and_published_immutability(client):
    policy_response = client.post(
        "/api/v1/policies",
        json={
            "name": "Travel policy",
            "category": "Travel",
            "summary": "Initial policy version",
            "effective_from": "2026-01-01",
            "rules": [],
        },
    )
    assert policy_response.status_code == 201
    policy = policy_response.json()["data"]
    version_id = policy["versions"][0]["id"]
    path = f"/api/v1/policies/{policy['id']}/versions/{version_id}/documents"

    upload = client.post(
        path,
        files={"file": ("travel-policy.pdf", b"%PDF-1.7 policy source", "application/pdf")},
        data={"category": "other"},
    )
    assert upload.status_code == 201
    document = upload.json()["data"]
    assert document["malware_scan_status"] == "not_scanned"
    assert client.get(path).json()["data"][0]["id"] == document["id"]

    downloaded = client.get(f"/api/v1/documents/{document['id']}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == b"%PDF-1.7 policy source"

    reviewed = client.post(
        f"/api/v1/policies/{policy['id']}/versions/{version_id}/lifecycle",
        json={"action": "submit_review"},
    )
    assert reviewed.status_code == 200
    published = client.post(
        f"/api/v1/policies/{policy['id']}/versions/{version_id}/lifecycle",
        json={"action": "publish"},
    )
    assert published.status_code == 200

    blocked_upload = client.post(
        path,
        files={"file": ("new.pdf", b"%PDF-1.7 new source", "application/pdf")},
    )
    blocked_delete = client.delete(f"/api/v1/documents/{document['id']}")
    assert blocked_upload.status_code == 409
    assert blocked_delete.status_code == 409
    assert client.get(f"/api/v1/documents/{document['id']}/download").status_code == 200