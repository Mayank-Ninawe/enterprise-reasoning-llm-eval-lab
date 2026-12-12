"""Deterministic policy lifecycle folding and event-chain integrity."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

GENESIS_HASH = "0" * 64
SCHEDULE_EVENT_TYPES = {"publish", "supersede", "withdraw", "restore_schedule"}
ADMIN_EVENT_TYPES = {"submit_review", "return_to_draft", "archive"}
SUPPORTED_EVENT_TYPES = SCHEDULE_EVENT_TYPES | ADMIN_EVENT_TYPES


class LifecycleFoldError(ValueError):
    """Raised when an event history is incomplete or contradictory."""


@dataclass(frozen=True)
class LifecycleEventData:
    id: UUID
    policy_id: UUID
    version_id: UUID
    event_sequence: int
    event_type: str
    event_batch_id: UUID | None
    effective_from: date | None
    effective_until: date | None
    target_version_id: UUID | None
    target_event_id: UUID | None
    scope_key: str
    scope_snapshot: dict[str, Any]
    actor_id: str
    request_id: str
    reason: str | None
    emergency: bool
    previous_hash: str
    event_hash: str


@dataclass(frozen=True)
class EffectiveIntervalData:
    version_id: UUID
    scope_key: str
    scope_snapshot: dict[str, Any]
    effective_from: date
    effective_until: date | None
    source_event_ids: tuple[UUID, ...]
    last_event_sequence: int


def event_hash_payload(
    *,
    event_id: UUID,
    policy_id: UUID,
    version_id: UUID,
    event_sequence: int,
    event_type: str,
    event_batch_id: UUID | None,
    effective_from: date | None,
    effective_until: date | None,
    target_version_id: UUID | None,
    target_event_id: UUID | None,
    scope_key: str,
    scope_snapshot: dict[str, Any],
    actor_id: str,
    request_id: str,
    reason: str | None,
    emergency: bool,
    previous_hash: str,
) -> str:
    payload = {
        "id": str(event_id),
        "policy_id": str(policy_id),
        "version_id": str(version_id),
        "event_sequence": event_sequence,
        "event_type": event_type,
        "event_batch_id": str(event_batch_id) if event_batch_id else None,
        "effective_from": effective_from.isoformat() if effective_from else None,
        "effective_until": effective_until.isoformat() if effective_until else None,
        "target_version_id": str(target_version_id) if target_version_id else None,
        "target_event_id": str(target_event_id) if target_event_id else None,
        "scope_key": scope_key,
        "scope_snapshot": scope_snapshot,
        "actor_id": actor_id,
        "request_id": request_id,
        "reason": reason,
        "emergency": emergency,
        "previous_hash": previous_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _overlaps(left: EffectiveIntervalData, right: EffectiveIntervalData) -> bool:
    return (
        left.effective_from <= (right.effective_until or date.max)
        and right.effective_from <= (left.effective_until or date.max)
    )


def _verify_hash_chain(events: list[LifecycleEventData]) -> None:
    previous_hash = GENESIS_HASH
    for expected_sequence, event in enumerate(events, start=1):
        if event.event_sequence != expected_sequence:
            raise LifecycleFoldError("Lifecycle event sequence is not contiguous.")
        if event.previous_hash != previous_hash:
            raise LifecycleFoldError("Lifecycle event hash chain is broken.")
        expected_hash = event_hash_payload(
            event_id=event.id,
            policy_id=event.policy_id,
            version_id=event.version_id,
            event_sequence=event.event_sequence,
            event_type=event.event_type,
            event_batch_id=event.event_batch_id,
            effective_from=event.effective_from,
            effective_until=event.effective_until,
            target_version_id=event.target_version_id,
            target_event_id=event.target_event_id,
            scope_key=event.scope_key,
            scope_snapshot=event.scope_snapshot,
            actor_id=event.actor_id,
            request_id=event.request_id,
            reason=event.reason,
            emergency=event.emergency,
            previous_hash=event.previous_hash,
        )
        if event.event_hash != expected_hash:
            raise LifecycleFoldError("Lifecycle event content hash is invalid.")
        if event.event_type not in SUPPORTED_EVENT_TYPES:
            raise LifecycleFoldError("Lifecycle event type is unsupported.")
        previous_hash = event.event_hash


def fold_policy_lifecycle(
    policy_id: UUID, events: list[LifecycleEventData]
) -> tuple[list[EffectiveIntervalData], str]:
    """Fold a complete policy history; sequence/hash order is the only authority."""
    ordered = sorted(events, key=lambda item: item.event_sequence)
    if any(event.policy_id != policy_id for event in ordered):
        raise LifecycleFoldError("Lifecycle history contains another policy.")
    if len({event.id for event in ordered}) != len(ordered):
        raise LifecycleFoldError("Lifecycle event IDs are duplicated.")
    _verify_hash_chain(ordered)

    intervals: list[EffectiveIntervalData] = []
    seen_publications: set[UUID] = set()
    seen_restorations: set[tuple[UUID, str, date, date | None]] = set()
    batches: list[list[LifecycleEventData]] = []
    for event in ordered:
        if batches and event.event_batch_id is not None and (
            batches[-1][0].event_batch_id == event.event_batch_id
        ):
            batches[-1].append(event)
        else:
            if event.event_batch_id is not None and any(
                batch[0].event_batch_id == event.event_batch_id for batch in batches
            ):
                raise LifecycleFoldError("Lifecycle event batch members are not contiguous.")
            batches.append([event])

    for batch in batches:
        if batch[0].event_batch_id is not None and len(batch) < 2:
            raise LifecycleFoldError("Lifecycle event batch is unsupported.")
        supersedes = [event for event in batch if event.event_type == "supersede"]
        publishes = [event for event in batch if event.event_type == "publish"]
        if batch[0].event_batch_id is not None and (
            len(batch) != 2 or len(supersedes) != 1 or len(publishes) != 1
        ):
            raise LifecycleFoldError("Lifecycle event batch is unsupported.")
        if supersedes or (len(batch) > 1 and any(
            event.event_type in SCHEDULE_EVENT_TYPES for event in batch
        )):
            if len(supersedes) != 1 or len(publishes) != 1 or len(batch) != 2:
                raise LifecycleFoldError("Supersession batch must contain one pair.")
            close_event, publish_event = supersedes[0], publishes[0]
            if (
                close_event.target_version_id != publish_event.version_id
                or publish_event.target_version_id != close_event.version_id
                or close_event.effective_from != publish_event.effective_from
                or close_event.effective_from is None
            ):
                raise LifecycleFoldError("Supersession batch members do not match.")
            matches = [
                interval for interval in intervals
                if interval.version_id == close_event.version_id
                and interval.scope_key == close_event.scope_key
                and (close_event.target_event_id is None
                     or close_event.target_event_id in interval.source_event_ids)
            ]
            if len(matches) != 1:
                raise LifecycleFoldError("Supersession target is missing or ambiguous.")
            prior = matches[0]
            boundary = close_event.effective_from
            if boundary <= prior.effective_from or (
                prior.effective_until is not None and boundary > prior.effective_until
            ):
                raise LifecycleFoldError("Supersession boundary contradicts its target.")
            intervals[intervals.index(prior)] = EffectiveIntervalData(
                **{
                    **prior.__dict__,
                    "effective_until": date.fromordinal(boundary.toordinal() - 1),
                    "source_event_ids": prior.source_event_ids + (close_event.id,),
                    "last_event_sequence": close_event.event_sequence,
                }
            )
            to_apply = [publish_event]
        else:
            to_apply = batch

        for event in to_apply:
            if event.event_type in ADMIN_EVENT_TYPES or event.event_type == "supersede":
                continue
            if event.event_type == "publish":
                if event.version_id in seen_publications:
                    raise LifecycleFoldError("A version has more than one publication event.")
                if event.effective_from is None or (
                    event.effective_until is not None
                    and event.effective_until < event.effective_from
                ):
                    raise LifecycleFoldError("Publication schedule is invalid.")
                candidate = EffectiveIntervalData(
                    version_id=event.version_id,
                    scope_key=event.scope_key,
                    scope_snapshot=event.scope_snapshot,
                    effective_from=event.effective_from,
                    effective_until=event.effective_until,
                    source_event_ids=(event.id,),
                    last_event_sequence=event.event_sequence,
                )
                if any(
                    item.scope_key == candidate.scope_key and _overlaps(item, candidate)
                    for item in intervals
                ):
                    raise LifecycleFoldError("Publication overlaps an existing interval.")
                intervals.append(candidate)
                seen_publications.add(event.version_id)
            elif event.event_type == "withdraw":
                if event.effective_from is None:
                    raise LifecycleFoldError("Withdrawal requires an effective date.")
                matches = [
                    interval for interval in intervals
                    if interval.version_id == event.version_id
                    and interval.scope_key == event.scope_key
                    and (event.target_event_id is None
                         or event.target_event_id in interval.source_event_ids)
                ]
                if len(matches) != 1:
                    raise LifecycleFoldError("Withdrawal target is missing or ambiguous.")
                target = matches[0]
                withdrawal_date = event.effective_from
                if target.effective_until is not None and withdrawal_date > target.effective_until:
                    raise LifecycleFoldError("Withdrawal is after the target interval.")
                if withdrawal_date <= target.effective_from:
                    intervals.remove(target)
                else:
                    intervals[intervals.index(target)] = EffectiveIntervalData(
                        **{
                            **target.__dict__,
                            "effective_until": date.fromordinal(withdrawal_date.toordinal() - 1),
                            "source_event_ids": target.source_event_ids + (event.id,),
                            "last_event_sequence": event.event_sequence,
                        }
                    )
            elif event.event_type == "restore_schedule":
                if event.effective_from is None or (
                    event.effective_until is not None
                    and event.effective_until < event.effective_from
                ):
                    raise LifecycleFoldError("Restoration schedule is invalid.")
                start, end = event.effective_from, event.effective_until
                restoration_key = (event.version_id, event.scope_key, start, end)
                if restoration_key in seen_restorations:
                    raise LifecycleFoldError("A restoration schedule is duplicated.")
                seen_restorations.add(restoration_key)
                for existing in list(intervals):
                    if existing.scope_key != event.scope_key or not _overlaps(
                        existing,
                        EffectiveIntervalData(
                            event.version_id,
                            event.scope_key,
                            event.scope_snapshot,
                            start,
                            end,
                            (event.id,),
                            event.event_sequence,
                        ),
                    ):
                        continue
                    if existing.effective_from < start and (
                        existing.effective_until is None or existing.effective_until >= start
                    ):
                        intervals[intervals.index(existing)] = EffectiveIntervalData(
                            **{
                                **existing.__dict__,
                                "effective_until": date.fromordinal(start.toordinal() - 1),
                                "source_event_ids": existing.source_event_ids + (event.id,),
                                "last_event_sequence": event.event_sequence,
                            }
                        )
                    elif start <= existing.effective_from and (
                        end is None or existing.effective_from <= end
                    ):
                        intervals.remove(existing)
                    else:
                        raise LifecycleFoldError("Restoration conflict cannot be resolved.")
                intervals.append(
                    EffectiveIntervalData(
                        event.version_id,
                        event.scope_key,
                        event.scope_snapshot,
                        start,
                        end,
                        (event.id,),
                        event.event_sequence,
                    )
                )

        for index, interval in enumerate(intervals):
            if any(
                interval.scope_key == other.scope_key
                and interval is not other
                and _overlaps(interval, other)
                for other in intervals[index + 1 :]
            ):
                raise LifecycleFoldError("Folded intervals overlap.")

    return intervals, (ordered[-1].event_hash if ordered else GENESIS_HASH)
