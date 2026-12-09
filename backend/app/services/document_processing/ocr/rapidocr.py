from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from threading import Lock
from typing import Any

from ..types import OcrLine
from .base import OcrError, OcrUnavailableError


class RapidOcrAdapter:
    def __init__(self) -> None:
        self._engine: Any | None = None
        self._engine_lock = Lock()
        self._recognition_lock = Lock()

    @property
    def engine_name(self) -> str:
        return "RapidOCR (ONNX Runtime CPU)"

    @property
    def engine_version(self) -> str | None:
        try:
            return version("rapidocr")
        except PackageNotFoundError:
            return None

    def _get_engine(self):
        if self._engine is None:
            with self._engine_lock:
                if self._engine is None:
                    try:
                        from rapidocr import RapidOCR
                    except ImportError as exc:
                        raise OcrUnavailableError(
                            "The local OCR dependencies are not installed."
                        ) from exc
                    try:
                        self._engine = RapidOCR()
                    except Exception as exc:
                        raise OcrUnavailableError(
                            "The local OCR engine could not be initialized."
                        ) from exc
        return self._engine

    def recognize(self, image) -> list[OcrLine]:
        engine = self._get_engine()
        try:
            with self._recognition_lock:
                result = engine(image)
        except Exception as exc:
            raise OcrError("The local OCR engine failed to process the page.") from exc

        if result is None or not getattr(result, "txts", None):
            return []

        texts = result.txts
        scores = getattr(result, "scores", None)
        boxes = getattr(result, "boxes", None)
        if scores is None:
            scores = []
        if boxes is None:
            boxes = []
        lines: list[OcrLine] = []
        for index, text in enumerate(texts):
            normalized = str(text).strip()
            if not normalized:
                continue
            score = float(scores[index]) if index < len(scores) else None
            if score is not None and not 0 <= score <= 1:
                score = None
            box = None
            if index < len(boxes) and boxes[index] is not None:
                box = [float(value) for point in boxes[index] for value in point]
            lines.append(OcrLine(normalized, score, box))
        return lines
