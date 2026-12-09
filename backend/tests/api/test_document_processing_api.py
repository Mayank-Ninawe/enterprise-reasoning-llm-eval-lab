from uuid import uuid4

import fitz

from backend.app.db.models import Case, Document, Workspace, WorkspaceMember
from backend.app.services.document_processing.worker import process_one


def _create_case(client):
    response = client.post(
        "/api/v1/cases",
        json={
            "title": "Processing test",
            "requester_name": "Test Requester",
            "merchant": "Example",
            "category": "Travel",
            "amount": "12.00",
            "currency": "USD",
            "expense_date": "2026-12-01",
        },
    )
    assert response.status_code == 201
    return response.json()["data"]["id"]


def test_upload_enqueues_and_processing_requests_are_idempotent(client):
    case_id = _create_case(client)
    upload = client.post(
        f"/api/v1/cases/{case_id}/documents",
        files={"file": ("receipt.pdf", b"%PDF-1.7 placeholder", "application/pdf")},
        data={"category": "invoice_receipt"},
    )
    assert upload.status_code == 201
    document_id = upload.json()["data"]["id"]
    assert upload.json()["data"]["processing_status"] == "queued"

    first = client.post(f"/api/v1/documents/{document_id}/process")
    second = client.post(f"/api/v1/documents/{document_id}/process")

    assert first.status_code == second.status_code == 202
    assert first.json()["data"]["job_id"] == second.json()["data"]["job_id"]
    status = client.get(f"/api/v1/documents/{document_id}/processing")
    assert status.status_code == 200
    assert status.json()["data"]["status"] == "queued"
    assert client.get(f"/api/v1/documents/{document_id}/extraction").status_code == 409


def test_digital_pdf_job_persists_extraction_and_provenance(client):
    case_id = _create_case(client)
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text(
        (72, 72),
        "Receipt\nMerchant: Example Store\nTransaction Date: 2026-01-03\n"
        "Currency: USD\nTotal: 12.50",
    )
    content = pdf.tobytes()
    pdf.close()
    upload = client.post(
        f"/api/v1/cases/{case_id}/documents",
        files={"file": ("receipt.pdf", content, "application/pdf")},
        data={"category": "invoice_receipt"},
    )
    assert upload.status_code == 201
    document_id = upload.json()["data"]["id"]

    processed = process_one(
        client.app.state.session_factory,
        client.app.state.storage,
        client.app.state.settings,
        "test-worker",
        object(),
    )

    assert processed is True
    status = client.get(f"/api/v1/documents/{document_id}/processing")
    extraction = client.get(f"/api/v1/documents/{document_id}/extraction")
    metadata = client.get(f"/api/v1/documents/{document_id}")
    assert status.json()["data"]["status"] == "succeeded"
    assert status.json()["data"]["page_count"] == 1
    assert metadata.json()["data"]["malware_scan_status"] == "not_scanned"
    total = extraction.json()["data"]["extraction"]["fields"]["total_amount"]
    assert total["status"] == "extracted"
    assert total["normalized_value"] == "12.50"
    evidence = total["evidence"][0]
    assert evidence["document_id"] == document_id
    assert evidence["page_number"] == 1
    assert evidence["source_quote"] in "Receipt\nMerchant: Example Store\nTransaction Date: 2026-01-03\nCurrency: USD\nTotal: 12.50"


def test_processing_results_are_workspace_scoped(client):
    workspace_id = uuid4()
    document_id = uuid4()
    with client.app.state.session_factory() as session:
        session.add(Workspace(id=workspace_id, name="Other Workspace", slug=f"other-{workspace_id}"))
        session.flush()
        session.add(
            WorkspaceMember(
                workspace_id=workspace_id,
                external_subject_id="other-user",
                role="owner",
                status="active",
            )
        )
        session.flush()
        case_id = uuid4()
        session.add(
            Case(
                id=case_id,
                workspace_id=workspace_id,
                case_number="OTHER-001",
                title="Other case",
                status="draft",
                created_by="other-user",
                updated_by="other-user",
                version=1,
            )
        )
        session.flush()
        session.add(
            Document(
                id=document_id,
                workspace_id=workspace_id,
                case_id=case_id,
                policy_version_id=None,
                original_filename="other.pdf",
                safe_display_filename="other.pdf",
                storage_key=f"{workspace_id}/case/{uuid4()}/{document_id}.bin",
                content_type_detected="application/pdf",
                file_extension=".pdf",
                file_size_bytes=12,
                sha256_hash="a" * 64,
                category="invoice_receipt",
                storage_status="stored",
                malware_scan_status="not_scanned",
                uploaded_by="other-user",
            )
        )
        session.commit()

    assert client.get(f"/api/v1/documents/{document_id}/processing").status_code == 404
