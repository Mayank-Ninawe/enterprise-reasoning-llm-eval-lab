from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest

from backend.app.storage import LocalStorage
from backend.app.storage.local import UploadTooLargeError


def test_streaming_limit_counts_actual_bytes_and_cleans_stage(tmp_path: Path):
    storage = LocalStorage(tmp_path / "uploads")
    with pytest.raises(UploadTooLargeError):
        storage.stage(BytesIO(b"0123456789"), max_bytes=5)
    assert list(storage.temporary_dir.glob("*.part")) == []


def test_generated_storage_key_round_trip_and_remove(tmp_path: Path):
    storage = LocalStorage(tmp_path / "uploads")
    workspace_id = uuid4()
    case_id = uuid4()
    document_id = uuid4()
    staged = storage.stage(BytesIO(b"private bytes"), max_bytes=100)
    key = storage.finalize(staged, workspace_id, "case", case_id, document_id)
    assert "original" not in key
    assert storage.resolve(key).read_bytes() == b"private bytes"
    storage.remove(key)
    assert not storage.resolve(key).exists()


def test_stale_temp_cleanup_only_removes_expired_stage_files(tmp_path: Path):
    storage = LocalStorage(tmp_path / "uploads")
    stale = storage.temporary_dir / "stale.part"
    fresh = storage.temporary_dir / "fresh.part"
    stale.write_bytes(b"old")
    fresh.write_bytes(b"new")
    stale.touch()
    fresh.touch()
    import os

    os.utime(stale, (1, 1))
    assert storage.cleanup_stale_temporary(max_age_seconds=60) == 1
    assert not stale.exists()
    assert fresh.exists()