from sqlalchemy.orm import Session

from ..core.auth import Principal
from ..repositories.overview_repository import OverviewRepository


def get_overview(session: Session, principal: Principal) -> dict[str, int | None]:
    return {
        **OverviewRepository.counts(session, principal.workspace_id),
        "evidence_accuracy": None,
        "exact_match_accuracy": None,
    }