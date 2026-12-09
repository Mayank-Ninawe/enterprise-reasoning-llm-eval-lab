import importlib
import os
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_project_root_key = os.path.normcase(os.path.abspath(PROJECT_ROOT))
if not any(
    os.path.normcase(os.path.abspath(entry or os.curdir)) == _project_root_key
    for entry in sys.path
):
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.document_processing.ocr.rapidocr import RapidOcrAdapter

MODEL_FILES = (
    "PP-OCRv6_det_small.onnx",
    "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
    "PP-OCRv6_rec_small.onnx",
)


def main() -> int:
    rapidocr = importlib.import_module("rapidocr")
    model_dir = Path(rapidocr.__file__).resolve().parent / "models"
    missing = [name for name in MODEL_FILES if not (model_dir / name).is_file()]
    if missing:
        print(
            "OCR smoke test not run: local model files are missing: "
            + ", ".join(missing),
            file=sys.stderr,
        )
        print(
            "After approving the model download, run from D:\\RuleTrace: "
            "& .\\.venv\\Scripts\\python.exe -c "
            '"from rapidocr.utils.download_models import download_models; download_models()"',
            file=sys.stderr,
        )
        return 2

    sample_path = PROJECT_ROOT / "data" / "phase4-samples" / "receipt.png"
    expected_text = "21.60"
    if sample_path.is_file():
        with Image.open(sample_path) as source:
            image = source.convert("RGB")
    else:
        expected_text = "12.50"
        image = Image.new("RGB", (1400, 360), "white")
        draw = ImageDraw.Draw(image)
        draw.text(
            (70, 90),
            f"RECEIPT TOTAL {expected_text}",
            fill="black",
            font=ImageFont.load_default(size=100),
        )

    model_files_before = {name for name in MODEL_FILES if (model_dir / name).is_file()}
    try:
        adapter = RapidOcrAdapter()
        lines = adapter.recognize(image)
    finally:
        image.close()

    recognized = " ".join(line.text for line in lines)
    normalized = re.sub(r"[^A-Z0-9.]", "", recognized.upper())
    print(f"Engine: {adapter.engine_name} {adapter.engine_version or 'unknown version'}")
    print(f"Model files: cached before inference ({len(model_files_before)}/{len(MODEL_FILES)} present)")
    print(f"Input: {'generated receipt.png' if sample_path.is_file() else 'in-memory synthetic receipt'}")
    print(f"Synthetic recognized text: {recognized}")
    if "RECEIPT" not in normalized or expected_text not in normalized:
        print("OCR smoke test failed: expected synthetic text was not recognized.", file=sys.stderr)
        return 1
    print("OCR smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
