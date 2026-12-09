from uuid import UUID

from sqlalchemy.orm import Session

from ..core.request_context import request_id_var
from ..db.models import CaseEvent


def record_case_event(
    session: Session,
    *,
    workspace_id: UUID,
    case_id: UUID,
    actor_subject_id: str,
    event_type: str,
    metadata: dict | None = None,
) -> None:
    session.add(
        CaseEvent(
            workspace_id=workspace_id,
            case_id=case_id,
            actor_subject_id=actor_subject_id,
            event_type=event_type,
            event_metadata=metadata or {},
            request_id=request_id_var.get(),
        )
    )