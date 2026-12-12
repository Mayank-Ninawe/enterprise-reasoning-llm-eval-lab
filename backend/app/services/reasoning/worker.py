from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.models import ReasoningRun

from .runner import process_reasoning_run


def lease_and_process_one(session: Session, *, worker_id: str | None = None) -> ReasoningRun | None:
    worker_id = worker_id or f"reasoning-worker-{uuid4()}"
    now = datetime.now(UTC)
    run = session.scalar(
        select(ReasoningRun)
        .where(
            ReasoningRun.status.in_(["queued", "running"]),
            ReasoningRun.next_attempt_at <= now,
        )
        .order_by(ReasoningRun.created_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if run is None:
        return None
    if run.status == "running" and run.lease_expires_at is not None and run.lease_expires_at > now:
        return None
    run.status = "running"
    run.worker_id = worker_id
    run.lease_expires_at = now + timedelta(minutes=15)
    run.started_at = run.started_at or now
    run.attempt_count += 1
    session.commit()
    try:
        return process_reasoning_run(
            session,
            workspace_id=run.workspace_id,
            run_id=run.id,
            worker_id=worker_id,
            lease_expires_at=run.lease_expires_at,
        )
    except Exception as error:  # noqa: BLE001
        if run.attempt_count >= run.maximum_attempts:
            run.status = "failed"
            run.error_code = "REASONING_EXECUTION_FAILED"
            run.error_message = "The reasoning run could not complete safely."
            run.completed_at = datetime.now(UTC)
            run.verification_state = "unknown"
        else:
            run.status = "queued"
            run.worker_id = None
            run.lease_expires_at = None
            run.next_attempt_at = datetime.now(UTC) + timedelta(
                seconds=min(3600, 30 * (2 ** max(0, run.attempt_count - 1)))
            )
            run.error_code = "REASONING_RETRY_SCHEDULED"
            run.error_message = str(error)[:300]
        session.commit()
        session.refresh(run)
        return run
