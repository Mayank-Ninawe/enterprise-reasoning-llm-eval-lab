import hashlib
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4


class UploadTooLargeError(ValueError):
    pass


@dataclass(frozen=True)
class StagedUpload:
    path: Path
    size_bytes: int
    sha256_hash: str


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        self.temporary_dir = self._ensure_directory(self.root / "temporary")

    def _ensure_directory(self, path: Path) -> Path:
        path.mkdir(parents=True, exist_ok=True)
        resolved = path.resolve(strict=True)
        if resolved != self.root and self.root not in resolved.parents:
            raise ValueError("Storage directory resolved outside the configured root.")
        current = resolved
        while current != self.root:
            if current.is_symlink():
                raise ValueError("Symlinks are not allowed in managed storage paths.")
            current = current.parent
        return resolved

    def stage(self, source: BinaryIO, max_bytes: int) -> StagedUpload:
        path = self.temporary_dir / f"{uuid4().hex}.part"
        digest = hashlib.sha256()
        size = 0
        try:
            with path.open("xb") as target:
                while chunk := source.read(64 * 1024):
                    size += len(chunk)
                    if size > max_bytes:
                        raise UploadTooLargeError("The upload exceeds the configured size limit.")
                    digest.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
            if size == 0:
                raise ValueError("Empty files are not allowed.")
            return StagedUpload(path, size, digest.hexdigest())
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def finalize(
        self,
        staged: StagedUpload,
        workspace_id: UUID,
        parent_kind: str,
        parent_id: UUID,
        document_id: UUID,
    ) -> str:
        if parent_kind not in {"case", "policy-version"}:
            raise ValueError("Unsupported storage parent type.")
        directory = self._ensure_directory(
            self.root / str(workspace_id) / parent_kind / str(parent_id)
        )
        target = directory / f"{document_id}.bin"
        self._assert_contained(target)
        os.replace(staged.path, target)
        return target.relative_to(self.root).as_posix()

    def resolve(self, storage_key: str) -> Path:
        parts = storage_key.split("/")
        if len(parts) != 4 or parts[1] not in {"case", "policy-version"} or not parts[3].endswith(".bin"):
            raise ValueError("Invalid managed storage key.")
        try:
            UUID(parts[0])
            UUID(parts[2])
            UUID(parts[3][:-4])
        except ValueError as exc:
            raise ValueError("Invalid managed storage key.") from exc
        target = self.root.joinpath(*parts)
        self._assert_contained(target)
        return target

    def remove(self, storage_key: str) -> None:
        self.resolve(storage_key).unlink(missing_ok=True)

    def cleanup_stale_temporary(self, max_age_seconds: int = 24 * 60 * 60) -> int:
        cutoff = time.time() - max_age_seconds
        removed = 0
        for path in self.temporary_dir.glob("*.part"):
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        return removed

    def _assert_contained(self, path: Path) -> None:
        if path.is_symlink():
            raise ValueError("Symlink targets are not allowed in managed storage.")
        resolved_parent = path.parent.resolve()
        resolved = resolved_parent / path.name
        if self.root not in resolved.parents:
            raise ValueError("Storage path resolved outside the configured root.")
        current = resolved_parent
        while current != self.root:
            if current.is_symlink():
                raise ValueError("Symlinks are not allowed in managed storage paths.")
            current = current.parent