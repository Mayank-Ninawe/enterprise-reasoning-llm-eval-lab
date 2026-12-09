from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ....core.auth import Principal, require_permission
from ....db.session import get_session
from ....services.overview_service import get_overview

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("")
def overview_endpoint(
    principal: Annotated[Principal, Depends(require_permission("case:read"))],
    session: Annotated[Session, Depends(get_session)],
) -> dict:
    return {"data": get_overview(session, principal)}