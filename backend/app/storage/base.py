from pathlib import Path
from typing import BinaryIO, Protocol
from uuid import UUID

from .local import StagedUpload


class StorageBackend(Protocol):
    root: Path

    def stage(self, source: BinaryIO, max_bytes: int) -> StagedUpload: ...

    def finalize(
        self,
        staged: StagedUpload,
        workspace_id: UUID,
        parent_kind: str,
        parent_id: UUID,
        document_id: UUID,
    ) -> str: ...

    def resolve(self, storage_key: str) -> Path: ...

    def remove(self, storage_key: str) -> None: ...

    def cleanup_stale_temporary(self, max_age_seconds: int = 24 * 60 * 60) -> int: ...