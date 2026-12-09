from datetime import date
from uuid import uuid4

from backend.app.db.models import (
    Case,
    Document,
    ExpenseClaim,
    Workspace,
    WorkspaceMember,
)


def test_foreign_workspace_document_cannot_be_downloaded_or_deleted(client, database):
    _, factory = database
    workspace_id = uuid4()
    case_id = uuid4()
    document_id = uuid4()
    with factory() as session:
        session.add(Workspace(id=workspace_id, name="Private", slug=f"private-{workspace_id}"))
        session.flush()
        session.add(
            WorkspaceMember(
                workspace_id=workspace_id,
                external_subject_id="foreign-user",
                role="owner",
            )
        )
        session.flush()
        session.add(
            Case(
                id=case_id,
                workspace_id=workspace_id,
                case_number="RT-PRIVATE-1",
                title="Private case",
                status="draft",
                created_by="foreign-user",
                updated_by="foreign-user",
            )
        )
        session.flush()
        session.add(
            ExpenseClaim(
                workspace_id=workspace_id,
                case_id=case_id,
                requester_name="Private User",
                merchant="Private Merchant",
                category="Travel",
                amount="99.00",
                currency="USD",
                expense_date=date(2026, 12, 1),
            )
        )
        session.add(
            Document(
                id=document_id,
                workspace_id=workspace_id,
                case_id=case_id,
                original_filename="private.pdf",
                safe_display_filename="private.pdf",
                storage_key=f"{workspace_id}/case/{case_id}/{document_id}.bin",
                content_type_detected="application/pdf",
                file_extension=".pdf",
                file_size_bytes=12,
                sha256_hash="a" * 64,
                category="invoice_receipt",
                uploaded_by="foreign-user",
            )
        )
        session.commit()

    assert client.get(f"/api/v1/documents/{document_id}/download").status_code == 404
    assert client.delete(f"/api/v1/documents/{document_id}").status_code == 404