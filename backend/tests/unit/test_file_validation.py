import zipfile
from pathlib import Path

import pytest

from backend.app.storage import (
    UploadValidationError,
    validate_staged_file,
    validate_upload_filename,
)


def test_valid_pdf_signature_is_detected(tmp_path: Path):
    path = tmp_path / "sample"
    path.write_bytes(b"%PDF-1.7 sample")
    assert validate_staged_file(path, ".pdf", "application/pdf") == "application/pdf"


def test_fake_pdf_is_rejected(tmp_path: Path):
    path = tmp_path / "sample"
    path.write_bytes(b"MZ executable")
    with pytest.raises(UploadValidationError):
        validate_staged_file(path, ".pdf", "application/pdf")


@pytest.mark.parametrize("filename", ["../invoice.pdf", "..\\invoice.pdf", "C:\\invoice.pdf"])
def test_path_components_are_rejected(filename: str):
    with pytest.raises(UploadValidationError):
        validate_upload_filename(filename)


def test_csv_rejects_binary_null_bytes(tmp_path: Path):
    path = tmp_path / "sample"
    path.write_bytes(b"column\x00,value")
    with pytest.raises(UploadValidationError):
        validate_staged_file(path, ".csv", "text/csv")


def test_valid_xlsx_structure_is_detected(tmp_path: Path):
    path = tmp_path / "workbook"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", "<workbook/>")
    assert validate_staged_file(
        path,
        ".xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ).endswith("spreadsheetml.sheet")


def test_xlsx_compression_ratio_is_limited(tmp_path: Path):
    path = tmp_path / "workbook"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", "<workbook/>")
        archive.writestr("xl/large.xml", "0" * 250_000)
    with pytest.raises(UploadValidationError, match="compression ratio"):
        validate_staged_file(path, ".xlsx", None)


def test_xlsx_path_traversal_entry_is_rejected(tmp_path: Path):
    path = tmp_path / "workbook"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", "<workbook/>")
        archive.writestr("../outside.xml", "payload")
    with pytest.raises(UploadValidationError, match="unsafe path"):
        validate_staged_file(path, ".xlsx", None)