from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .ocr import OcrAdapter
from .types import DocumentProcessingError, ProcessingPage

MAX_IMAGE_PIXELS = 20_000_000
MAX_DOCUMENT_CHARACTERS = 1_000_000


def validate_image(path: Path, max_pixels: int | None = None) -> tuple[int, int]:
    max_pixels = MAX_IMAGE_PIXELS if max_pixels is None else max_pixels
    try:
        with Image.open(path) as image:
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > max_pixels:
                raise DocumentProcessingError("IMAGE_PIXEL_LIMIT", "The image exceeds the pixel limit.")
            image.verify()
            return width, height
    except DocumentProcessingError:
        raise
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise DocumentProcessingError("INVALID_IMAGE", "The image file could not be decoded.") from exc


def normalize_image(path: Path, max_pixels: int | None = None) -> Image.Image:
    max_pixels = MAX_IMAGE_PIXELS if max_pixels is None else max_pixels
    validate_image(path, max_pixels)
    try:
        with Image.open(path) as image:
            oriented = ImageOps.exif_transpose(image)
            return oriented.convert("RGB")
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise DocumentProcessingError("INVALID_IMAGE", "The image file could not be decoded.") from exc


def process_image(
    path: Path,
    ocr: OcrAdapter,
    max_pixels: int | None = None,
    max_characters: int = MAX_DOCUMENT_CHARACTERS,
) -> list[ProcessingPage]:
    max_pixels = MAX_IMAGE_PIXELS if max_pixels is None else max_pixels
    image = normalize_image(path, max_pixels)
    width, height = image.size
    try:
        lines = ocr.recognize(np.asarray(image))
    finally:
        image.close()
    text = "\n".join(line.text for line in lines)
    if len(text) > max_characters:
        raise DocumentProcessingError(
            "DOCUMENT_TEXT_LIMIT", "The extracted text exceeds the document limit."
        )
    return [
        ProcessingPage(
            page_number=1,
            extracted_text=text,
            extraction_method="ocr",
            metadata={
                "width": width,
                "height": height,
                "ocr_lines": [
                    {"text": line.text, "confidence": line.confidence, "bounding_box": line.bounding_box}
                    for line in lines
                ],
            },
            ocr_engine=ocr.engine_name,
            ocr_engine_version=ocr.engine_version,
        )
    ]
