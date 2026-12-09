from .base import OcrAdapter, OcrError, OcrUnavailableError
from .rapidocr import RapidOcrAdapter

__all__ = ["OcrAdapter", "OcrError", "OcrUnavailableError", "RapidOcrAdapter"]
