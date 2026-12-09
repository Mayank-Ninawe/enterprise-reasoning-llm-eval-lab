from datetime import date
from uuid import uuid4

from backend.app.db.models import Case, ExpenseClaim, Workspace, WorkspaceMember


def test_other_workspace_case_is_not_visible(client, database):
    _, factory = database
    case_id = uuid4()
    other_workspace_id = uuid4()
    with factory() as session:
        session.add(
            Workspace(id=other_workspace_id, name="Private", slug=f"private-{other_workspace_id}")
        )
        session.flush()
        session.add(
            WorkspaceMember(
                workspace_id=other_workspace_id,
                external_subject_id="another-user",
                role="owner",
            )
        )
        session.flush()
        session.add(
            Case(
                id=case_id,
                workspace_id=other_workspace_id,
                case_number="RT-OTHER-001",
                title="Private case",
                status="draft",
                created_by="another-user",
                updated_by="another-user",
            )
        )
        session.flush()
        session.add(
            ExpenseClaim(
                workspace_id=other_workspace_id,
                case_id=case_id,
                requester_name="Private User",
                merchant="Private Merchant",
                category="Travel",
                amount="99.00",
                currency="USD",
                expense_date=date(2026, 12, 1),
            )
        )
        session.commit()

    detail = client.get(f"/api/v1/cases/{case_id}")
    update = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"title": "attempt", "version": 1},
    )
    assert detail.status_code == 404
    assert update.status_code == 404


def test_client_workspace_header_cannot_change_principal(client):
    response = client.get(
        "/api/v1/cases",
        headers={"X-Workspace-ID": "22222222-2222-4222-8222-222222222222"},
    )
    assert response.status_code == 200