from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text

router = APIRouter(tags=["health"])


@router.get("/health")
def legacy_health() -> dict[str, str]:
    return {"status": "ok", "service": "ruletrace-api", "version": "0.1.0"}


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "live"}


@router.get("/health/ready")
def ready(request: Request) -> dict[str, str]:
    try:
        with request.app.state.session_factory() as session:
            session.execute(text("select 1"))
        storage = request.app.state.storage
        if not storage.root.is_dir():
            raise OSError("storage unavailable")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="A required service is not ready.") from exc
    return {"status": "ready"}