from collections.abc import Sequence
from typing import Protocol

from ..types import OcrLine


class OcrError(RuntimeError):
    pass


class OcrUnavailableError(OcrError):
    pass


class OcrAdapter(Protocol):
    @property
    def engine_name(self) -> str: ...

    @property
    def engine_version(self) -> str | None: ...

    def recognize(self, image) -> Sequence[OcrLine]: ...
