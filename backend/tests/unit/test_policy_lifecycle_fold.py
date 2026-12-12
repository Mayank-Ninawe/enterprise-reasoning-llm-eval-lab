from datetime import date
from uuid import uuid4

import pytest

from backend.app.services.policy_lifecycle_fold import (
    GENESIS_HASH,
    LifecycleEventData,
    LifecycleFoldError,
    event_hash_payload,
    fold_policy_lifecycle,
)


def event(
    policy_id,
    version_id,
    sequence,
    event_type,
    previous_hash,
    *,
    start=None,
    end=None,
    batch_id=None,
    target_version_id=None,
):
    event_id = uuid4()
    content_hash = event_hash_payload(
        event_id=event_id,
        policy_id=policy_id,
        version_id=version_id,
        event_sequence=sequence,
        event_type=event_type,
        event_batch_id=batch_id,
        effective_from=start,
        effective_until=end,
        target_version_id=target_version_id,
        target_event_id=None,
        scope_key="global",
        scope_snapshot={},
        actor_id="test-actor",
        request_id="test-request",
        reason=None,
        emergency=False,
        previous_hash=previous_hash,
    )
    return LifecycleEventData(
        id=event_id,
        policy_id=policy_id,
        version_id=version_id,
        event_sequence=sequence,
        event_type=event_type,
        event_batch_id=batch_id,
        effective_from=start,
        effective_until=end,
        target_version_id=target_version_id,
        target_event_id=None,
        scope_key="global",
        scope_snapshot={},
        actor_id="test-actor",
        request_id="test-request",
        reason=None,
        emergency=False,
        previous_hash=previous_hash,
        event_hash=content_hash,
    )


def test_fold_supersession_closes_inclusive_interval_atomically():
    policy_id, prior_id, successor_id, batch_id = (
        uuid4(), uuid4(), uuid4(), uuid4()
    )
    first = event(
        policy_id,
        prior_id,
        1,
        "publish",
        GENESIS_HASH,
        start=date(2026, 1, 1),
    )
    close = event(
        policy_id,
        prior_id,
        2,
        "supersede",
        first.event_hash,
        start=date(2027, 1, 1),
        batch_id=batch_id,
        target_version_id=successor_id,
    )
    publish = event(
        policy_id,
        successor_id,
        3,
        "publish",
        close.event_hash,
        start=date(2027, 1, 1),
        batch_id=batch_id,
        target_version_id=prior_id,
    )

    intervals, history_hash = fold_policy_lifecycle(
        policy_id, [first, close, publish]
    )

    assert [(item.version_id, item.effective_from, item.effective_until) for item in intervals] == [
        (prior_id, date(2026, 1, 1), date(2026, 12, 31)),
        (successor_id, date(2027, 1, 1), None),
    ]
    assert history_hash == publish.event_hash


def test_fold_rejects_sequence_gaps_and_corrupt_hashes():
    policy_id, version_id = uuid4(), uuid4()
    first = event(
        policy_id,
        version_id,
        1,
        "publish",
        GENESIS_HASH,
        start=date(2026, 1, 1),
    )
    gapped = event(
        policy_id,
        uuid4(),
        3,
        "publish",
        first.event_hash,
        start=date(2027, 1, 1),
    )
    with pytest.raises(LifecycleFoldError, match="contiguous"):
        fold_policy_lifecycle(policy_id, [first, gapped])

    tampered = LifecycleEventData(
        **{**first.__dict__, "reason": "modified after append"}
    )
    with pytest.raises(LifecycleFoldError, match="hash"):
        fold_policy_lifecycle(policy_id, [tampered])


def test_fold_rejects_mismatched_supersession_batch_targets():
    policy_id, prior_id, successor_id, batch_id = (
        uuid4(), uuid4(), uuid4(), uuid4()
    )
    first = event(
        policy_id,
        prior_id,
        1,
        "publish",
        GENESIS_HASH,
        start=date(2026, 1, 1),
    )
    close = event(
        policy_id,
        prior_id,
        2,
        "supersede",
        first.event_hash,
        start=date(2027, 1, 1),
        batch_id=batch_id,
        target_version_id=successor_id,
    )
    publish = event(
        policy_id,
        successor_id,
        3,
        "publish",
        close.event_hash,
        start=date(2027, 1, 1),
        batch_id=batch_id,
        target_version_id=uuid4(),
    )

    with pytest.raises(LifecycleFoldError, match="members do not match"):
        fold_policy_lifecycle(policy_id, [first, close, publish])


def test_fold_rejects_unpaired_event_batches():
    policy_id, version_id = uuid4(), uuid4()
    batched_publish = event(
        policy_id,
        version_id,
        1,
        "publish",
        GENESIS_HASH,
        start=date(2026, 1, 1),
        batch_id=uuid4(),
    )

    with pytest.raises(LifecycleFoldError, match="batch is unsupported"):
        fold_policy_lifecycle(policy_id, [batched_publish])


def test_fold_rejects_duplicate_restoration_schedule():
    policy_id, original_id, restored_id = uuid4(), uuid4(), uuid4()
    first = event(
        policy_id,
        original_id,
        1,
        "publish",
        GENESIS_HASH,
        start=date(2026, 1, 1),
        end=date(2026, 3, 31),
    )
    restoration = event(
        policy_id,
        restored_id,
        2,
        "restore_schedule",
        first.event_hash,
        start=date(2026, 4, 1),
        end=date(2026, 6, 30),
    )
    duplicate = event(
        policy_id,
        restored_id,
        3,
        "restore_schedule",
        restoration.event_hash,
        start=date(2026, 4, 1),
        end=date(2026, 6, 30),
    )

    with pytest.raises(LifecycleFoldError, match="duplicated"):
        fold_policy_lifecycle(policy_id, [first, restoration, duplicate])
