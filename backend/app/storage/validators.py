import codecs
import zipfile
from pathlib import Path, PureWindowsPath


class UploadValidationError(ValueError):
    pass


SIGNATURES = {
    ".pdf": (b"%PDF-", "application/pdf"),
    ".png": (b"\x89PNG\r\n\x1a\n", "image/png"),
    ".jpg": (b"\xff\xd8\xff", "image/jpeg"),
    ".jpeg": (b"\xff\xd8\xff", "image/jpeg"),
    ".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "application/vnd.ms-excel"),
}
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
GENERIC_MIME = "application/octet-stream"
MAX_ARCHIVE_ENTRIES = 500
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100


def validate_upload_filename(filename: str) -> tuple[str, str]:
    if not filename or len(filename) > 255 or "\x00" in filename:
        raise UploadValidationError("The filename is invalid.")
    windows_path = PureWindowsPath(filename)
    if windows_path.drive or "/" in filename or "\\" in filename:
        raise UploadValidationError("Path components are not allowed in uploaded filenames.")
    if any(part == ".." for part in filename.split(".")):
        raise UploadValidationError("Path traversal filenames are not allowed.")
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".csv", ".xlsx", ".xls", ".png", ".jpg", ".jpeg"}:
        raise UploadValidationError("This file type is not supported.")
    display = "".join(ch for ch in filename if ch.isprintable()).strip()
    if not display:
        raise UploadValidationError("The filename is invalid.")
    return display[:255], suffix


def _validate_csv(path: Path) -> str:
    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
    try:
        with path.open("rb") as source:
            while chunk := source.read(64 * 1024):
                if b"\x00" in chunk:
                    raise UploadValidationError("CSV documents must be text, not binary data.")
                decoder.decode(chunk)
        decoder.decode(b"", final=True)
    except UnicodeDecodeError as exc:
        raise UploadValidationError("CSV documents must use UTF-8 text encoding.") from exc
    return "text/csv"


def _validate_xlsx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise UploadValidationError("Spreadsheet archive contains too many entries.")
            total_uncompressed = 0
            for entry in entries:
                normalized = entry.filename.replace("\\", "/")
                if normalized.startswith("/") or ":" in normalized or ".." in normalized.split("/"):
                    raise UploadValidationError("Spreadsheet archive contains an unsafe path.")
                total_uncompressed += entry.file_size
                if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
                    raise UploadValidationError("Spreadsheet archive exceeds the expanded size limit.")
                if entry.file_size and (
                    entry.compress_size == 0
                    or entry.file_size / entry.compress_size > MAX_COMPRESSION_RATIO
                ):
                    raise UploadValidationError("Spreadsheet archive compression ratio is unsafe.")
            names = {entry.filename for entry in entries}
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise UploadValidationError("The XLSX workbook structure is invalid.")
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        raise UploadValidationError("The XLSX workbook structure is invalid.") from exc
    return XLSX_MIME


def validate_staged_file(path: Path, extension: str, declared_content_type: str | None) -> str:
    if not path.is_file() or path.stat().st_size == 0:
        raise UploadValidationError("Empty files are not allowed.")
    if extension == ".csv":
        detected = _validate_csv(path)
    elif extension == ".xlsx":
        detected = _validate_xlsx(path)
    else:
        signature, detected = SIGNATURES[extension]
        with path.open("rb") as source:
            if source.read(len(signature)) != signature:
                raise UploadValidationError("The file contents do not match the filename extension.")

    declared = (declared_content_type or "").split(";", maxsplit=1)[0].strip().lower()
    if declared and declared not in {detected, GENERIC_MIME}:
        raise UploadValidationError("The declared content type does not match the detected file type.")
    return detected