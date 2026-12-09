from datetime import date
from uuid import uuid4

from backend.app.db.models import Case, Document, ExpenseClaim, Workspace


def test_overview_reports_workspace_records_only(client, database):
    _, factory = database
    from backend.tests.conftest import TEST_WORKSPACE_ID

    case_id = uuid4()
    document_id = uuid4()
    with factory() as session:
        session.add(
            Case(
                id=case_id,
                workspace_id=TEST_WORKSPACE_ID,
                case_number="RT-OVERVIEW-1",
                title="Overview claim",
                status="submitted",
                created_by="local-development-admin",
                updated_by="local-development-admin",
            )
        )
        session.flush()
        session.add(
            ExpenseClaim(
                workspace_id=TEST_WORKSPACE_ID,
                case_id=case_id,
                requester_name="Example Requester",
                merchant="Example Merchant",
                category="Travel",
                amount="10.00",
                currency="USD",
                expense_date=date(2026, 12, 1),
            )
        )
        session.add(
            Document(
                id=document_id,
                workspace_id=TEST_WORKSPACE_ID,
                case_id=case_id,
                original_filename="receipt.pdf",
                safe_display_filename="receipt.pdf",
                storage_key=f"{TEST_WORKSPACE_ID}/case/{case_id}/{document_id}.bin",
                content_type_detected="application/pdf",
                file_extension=".pdf",
                file_size_bytes=12,
                sha256_hash="b" * 64,
                category="invoice_receipt",
                uploaded_by="local-development-admin",
            )
        )
        other_workspace = uuid4()
        session.add(Workspace(id=other_workspace, name="Other", slug=f"overview-{other_workspace}"))
        session.commit()

    response = client.get("/api/v1/overview")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_cases"] == 1
    assert data["submitted_cases"] == 1
    assert data["total_documents"] == 1
    assert data["evidence_accuracy"] is None