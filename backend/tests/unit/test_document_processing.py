import csv
from pathlib import Path

import fitz
import openpyxl
import pytest
from PIL import Image

from backend.app.services.document_processing.image_processor import (
    process_image,
    validate_image,
)
from backend.app.services.document_processing.ocr.base import OcrLine
from backend.app.services.document_processing.pdf_processor import (
    OcrDecision,
    process_pdf,
    should_run_ocr,
)
from backend.app.services.document_processing.spreadsheet_processor import (
    process_csv,
    process_xlsx,
)
from backend.app.services.document_processing.types import DocumentProcessingError


class StubOcr:
    engine_name = "stub"
    engine_version = "1"

    def __init__(self):
        self.calls = 0

    def recognize(self, _image):
        self.calls += 1
        return [OcrLine("Receipt Total 12.50", 0.88)]


def _pdf(path: Path, pages: list[str | None]) -> None:
    document = fitz.open()
    for text in pages:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    document.save(path)
    document.close()


def test_ocr_decision_covers_digital_empty_sparse_and_image_dominated_pages():
    assert should_run_ocr("A sufficiently long digital page with readable text", {}).reason == (
        "digital_text_sufficient"
    )
    assert should_run_ocr("", {}).reason == "no_extractable_text"
    assert should_run_ocr("tiny", {}).reason == "insufficient_text_content"
    assert should_run_ocr("tiny", {"image_coverage": 0.8}).reason == "image_dominated_page"
    assert isinstance(should_run_ocr("", {}), OcrDecision)


def test_pdf_skips_native_text_and_ocr_processes_scanned_pages(tmp_path):
    path = tmp_path / "hybrid.pdf"
    _pdf(path, ["Invoice from Example Merchant with enough digital text", None])
    ocr = StubOcr()

    pages = process_pdf(path, ocr)

    assert [page.extraction_method for page in pages] == ["digital_text", "ocr"]
    assert [page.page_number for page in pages] == [1, 2]
    assert ocr.calls == 1
    assert pages[1].metadata["ocr_decision_reason"] == "no_extractable_text"


def test_pdf_rejects_encrypted_and_malformed_files(tmp_path):
    encrypted_path = tmp_path / "encrypted.pdf"
    document = fitz.open()
    document.new_page()
    document.save(
        encrypted_path,
        encryption=fitz.PDF_ENCRYPT_AES_256,
        user_pw="user",
        owner_pw="owner",
    )
    document.close()
    with pytest.raises(DocumentProcessingError, match="Encrypted"):
        process_pdf(encrypted_path, StubOcr())

    malformed_path = tmp_path / "bad.pdf"
    malformed_path.write_bytes(b"not a pdf")
    with pytest.raises(DocumentProcessingError, match="could not be opened"):
        process_pdf(malformed_path, StubOcr())


def test_image_validation_and_orientation_normalization(tmp_path, monkeypatch):
    path = tmp_path / "receipt.jpg"
    Image.new("RGB", (20, 10), color="white").save(path, format="JPEG")
    ocr = StubOcr()
    page = process_image(path, ocr)[0]
    assert page.extraction_method == "ocr"
    assert page.page_number == 1
    assert ocr.calls == 1

    import backend.app.services.document_processing.image_processor as processor

    monkeypatch.setattr(processor, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(DocumentProcessingError, match="pixel limit"):
        validate_image(path)


def test_csv_keeps_empty_cells_and_original_row_numbers(tmp_path):
    path = tmp_path / "expenses.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        csv.writer(output).writerows([["Date", "Total", "Note"], ["2026-01-03", "12.50", ""]])

    page = process_csv(path)[0]

    assert page.metadata["rows"][1]["row_number"] == 2
    assert page.metadata["rows"][1]["values"] == ["2026-01-03", "12.50", ""]
    assert page.extracted_text.endswith("2026-01-03 | 12.50 | ")


def test_xlsx_formula_without_cached_value_is_not_interpreted(tmp_path):
    path = tmp_path / "formula.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Expenses"
    sheet.append(["Total"])
    sheet.append(["=SUM(1,2)"])
    workbook.save(path)
    workbook.close()

    page = process_xlsx(path)[0]

    cell = page.metadata["rows"][1]["cells"][0]
    assert cell["cell"] == "A2"
    assert cell["formula_result_available"] is False
    assert len(page.metadata["rows"]) == 2


def test_xlsx_row_limit_is_enforced(tmp_path, monkeypatch):
    path = tmp_path / "rows.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.append(["one"])
    workbook.active.append(["two"])
    workbook.save(path)
    workbook.close()

    import backend.app.services.document_processing.spreadsheet_processor as processor

    monkeypatch.setattr(processor, "MAX_SPREADSHEET_ROWS", 1)
    with pytest.raises(DocumentProcessingError, match="row limit"):
        process_xlsx(path)
