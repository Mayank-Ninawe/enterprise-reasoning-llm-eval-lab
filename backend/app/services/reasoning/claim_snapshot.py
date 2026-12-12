from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from backend.app.schemas.reasoning_facts import ClaimSnapshot


def _read(source: Any, name: str, default: Any = None) -> Any:
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)


def _decimal(value: Any) -> Decimal:
    if isinstance(value, float):
        raise TypeError("Claim snapshot monetary values cannot be binary floats.")
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except Exception as error:
        raise ValueError("Claim amount must be a decimal value.") from error


def create_claim_snapshot(
    case: Any,
    claim: Any | None = None,
    *,
    captured_at: datetime | None = None,
) -> ClaimSnapshot:
    """Capture only the case/claim fields; requester identity is not HR identity."""
    claim = claim if claim is not None else case
    case_id = _read(case, "id")
    workspace_id = _read(case, "workspace_id")
    version = _read(case, "version", 1)
    if not isinstance(case_id, UUID) or not isinstance(workspace_id, UUID):
        raise TypeError("Case and workspace UUIDs are required for an immutable snapshot.")
    snapshot_id = uuid5(NAMESPACE_URL, f"ruletrace:claim:{workspace_id}:{case_id}:{version}")
    return ClaimSnapshot(
        snapshot_id=snapshot_id,
        workspace_id=workspace_id,
        case_id=case_id,
        case_version=version,
        title=_read(case, "title", ""),
        requester_name=_read(claim, "requester_name", ""),
        merchant=_read(claim, "merchant", ""),
        category=_read(claim, "category", ""),
        amount=_decimal(_read(claim, "amount")),
        currency=_read(claim, "currency", ""),
        expense_date=_read(claim, "expense_date"),
        description=_read(claim, "description"),
        captured_at=captured_at,
    )
