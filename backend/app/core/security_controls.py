from __future__ import annotations

import hashlib
import hmac
import logging
import time
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import TYPE_CHECKING

from sqlalchemy import case, delete, func
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from ..db.models.security import SecurityAuditEvent, SecurityRateLimitBucket
from .exceptions import AppError

if TYPE_CHECKING:
    from starlette.requests import Request

    from .auth import Principal

logger = logging.getLogger(__name__)
_cleanup_lock = Lock()
_last_cleanup_monotonic = 0.0


def _digest(scope: str, identifier: str, hash_key: str) -> str:
    material = f"ruletrace:{scope}:{identifier}".encode("utf-8", errors="strict")
    return hmac.new(hash_key.encode("utf-8"), material, hashlib.sha256).hexdigest()


def _maybe_cleanup_rate_limit_rows(session: Session) -> None:
    """Best-effort retention cleanup; the counters themselves remain DB-shared."""
    global _last_cleanup_monotonic
    now_monotonic = time.monotonic()
    if now_monotonic - _last_cleanup_monotonic < 900:
        return
    with _cleanup_lock:
        now_monotonic = time.monotonic()
        if now_monotonic - _last_cleanup_monotonic < 900:
            return
        _last_cleanup_monotonic = now_monotonic
    try:
        cutoff = datetime.now(UTC) - timedelta(days=1)
        session.execute(
            delete(SecurityRateLimitBucket).where(SecurityRateLimitBucket.updated_at < cutoff)
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.exception("security_rate_limit_cleanup_failed")


def consume_rate_limit(
    session: Session,
    scope: str,
    identifier: str,
    *,
    hash_key: str,
    now: float | None = None,
    window_seconds: int = 60,
) -> int:
    """Atomically increment a fixed-window counter in shared database storage."""
    if window_seconds < 1:
        raise ValueError("window_seconds must be positive")
    key_hash = _digest(scope, identifier, hash_key)
    window_start = int((time.time() if now is None else now) // window_seconds)
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        insert_statement = postgresql_insert(SecurityRateLimitBucket)
    elif dialect == "sqlite":
        insert_statement = sqlite_insert(SecurityRateLimitBucket)
    else:
        raise RuntimeError(f"Unsupported rate-limit database dialect: {dialect}")

    table = SecurityRateLimitBucket.__table__
    statement = insert_statement.values(
        key_hash=key_hash,
        window_start=window_start,
        request_count=1,
        updated_at=func.now(),
    )
    statement = statement.on_conflict_do_update(
        index_elements=[table.c.key_hash],
        set_={
            "window_start": window_start,
            "request_count": case(
                (table.c.window_start == window_start, table.c.request_count + 1),
                else_=1,
            ),
            "updated_at": func.now(),
        },
    ).returning(table.c.request_count)

    _maybe_cleanup_rate_limit_rows(session)
    count = session.execute(statement).scalar_one()
    session.commit()
    return int(count)


def enforce_rate_limit(
    session: Session,
    scope: str,
    identifier: str,
    limit: int,
    *,
    hash_key: str,
    now: float | None = None,
) -> int:
    count = consume_rate_limit(session, scope, identifier, hash_key=hash_key, now=now)
    if count > limit:
        raise AppError(
            429,
            "RATE_LIMIT_EXCEEDED",
            "Too many requests. Please wait before trying again.",
        )
    return count


def record_security_event(
    session: Session,
    request: Request,
    *,
    event_type: str,
    outcome: str,
    principal: Principal | None = None,
    reason_code: str | None = None,
    metadata: dict | None = None,
    hash_key: str,
    strict: bool = False,
) -> None:
    """Persist a minimal security decision; never stores tokens, bodies, or raw IPs."""
    peer = request.client.host if request.client else None
    source_ip_hash = _digest("audit-ip", peer, hash_key) if peer else None
    request_id = getattr(request.state, "request_id", "-")
    safe_metadata = dict(metadata or {})
    event = SecurityAuditEvent(
        workspace_id=principal.workspace_id if principal else None,
        actor_subject_id=principal.subject_id if principal else None,
        event_type=event_type,
        outcome=outcome,
        reason_code=reason_code,
        request_id=str(request_id)[:64],
        http_method=request.method[:10],
        request_path=request.url.path[:512],
        source_ip_hash=source_ip_hash,
        event_metadata=safe_metadata,
    )
    try:
        session.add(event)
        session.commit()
    except Exception as exc:
        session.rollback()
        logger.exception("security_audit_write_failed event_type=%s", event_type)
        if strict:
            raise AppError(
                503,
                "SECURITY_AUDIT_UNAVAILABLE",
                "The security audit service is temporarily unavailable.",
            ) from exc
