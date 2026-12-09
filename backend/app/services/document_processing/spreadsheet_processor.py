import csv
import zipfile
from datetime import date, datetime
from itertools import zip_longest
from pathlib import Path

import openpyxl
import xlrd

from .types import DocumentProcessingError, ProcessingPage

MAX_SPREADSHEET_ROWS = 10_000
MAX_SPREADSHEET_COLUMNS = 128
MAX_SPREADSHEET_CHARACTERS = 1_000_000


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _render_rows(
    sheet_name: str,
    rows: list[list],
    metadata_rows: list[dict],
    max_characters: int = MAX_SPREADSHEET_CHARACTERS,
) -> ProcessingPage:
    lines = [" | ".join(_cell_text(value) for value in row) for row in rows]
    text = "\n".join(lines)
    if len(text) > max_characters:
        raise DocumentProcessingError("SPREADSHEET_TEXT_LIMIT", "Spreadsheet text exceeds the document limit.")
    return ProcessingPage(
        page_number=1,
        extracted_text=text,
        extraction_method="spreadsheet",
        metadata={"sheet_name": sheet_name, "rows": metadata_rows},
    )


def process_csv(
    path: Path,
    max_rows: int | None = None,
    max_columns: int | None = None,
    max_characters: int | None = None,
) -> list[ProcessingPage]:
    max_rows = MAX_SPREADSHEET_ROWS if max_rows is None else max_rows
    max_columns = MAX_SPREADSHEET_COLUMNS if max_columns is None else max_columns
    max_characters = (
        MAX_SPREADSHEET_CHARACTERS if max_characters is None else max_characters
    )
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.reader(source, strict=True)
            rows = []
            for row_number, row in enumerate(reader, start=1):
                if row_number > max_rows:
                    raise DocumentProcessingError("SPREADSHEET_ROW_LIMIT", "CSV exceeds the row limit.")
                if len(row) > max_columns:
                    raise DocumentProcessingError("SPREADSHEET_COLUMN_LIMIT", "CSV exceeds the column limit.")
                rows.append(row)
    except DocumentProcessingError:
        raise
    except (OSError, UnicodeError, csv.Error) as exc:
        raise DocumentProcessingError("INVALID_CSV", "The CSV file could not be parsed.") from exc
    if not rows:
        return [_render_rows("CSV", [], [], max_characters)]
    header = rows[0]
    provenance = [
        {
            "row_number": row_number,
            "values": row,
            "columns": [
                {"column_index": index + 1, "column_name": header[index] if index < len(header) else None}
                for index in range(len(row))
            ],
        }
        for row_number, row in enumerate(rows, start=1)
    ]
    return [_render_rows("CSV", rows, provenance, max_characters)]


def _xlsx_sheets(path: Path):
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 500 or sum(entry.file_size for entry in entries) > 100 * 1024 * 1024:
                raise DocumentProcessingError("SPREADSHEET_ARCHIVE_LIMIT", "The XLSX archive exceeds safety limits.")
            if any(entry.file_size and entry.compress_size == 0 for entry in entries):
                raise DocumentProcessingError("INVALID_XLSX", "The XLSX archive is malformed.")
        formulas_book = openpyxl.load_workbook(path, read_only=True, data_only=False)
        values_book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except DocumentProcessingError:
        raise
    except (OSError, ValueError, zipfile.BadZipFile, openpyxl.utils.exceptions.InvalidFileException) as exc:
        raise DocumentProcessingError("INVALID_XLSX", "The XLSX workbook could not be opened.") from exc
    return formulas_book, values_book


def process_xlsx(
    path: Path,
    max_rows: int | None = None,
    max_columns: int | None = None,
    max_characters: int | None = None,
) -> list[ProcessingPage]:
    max_rows = MAX_SPREADSHEET_ROWS if max_rows is None else max_rows
    max_columns = MAX_SPREADSHEET_COLUMNS if max_columns is None else max_columns
    max_characters = (
        MAX_SPREADSHEET_CHARACTERS if max_characters is None else max_characters
    )
    formulas_book, values_book = _xlsx_sheets(path)
    pages = []
    try:
        if len(values_book.worksheets) > 100:
            raise DocumentProcessingError("SPREADSHEET_SHEET_LIMIT", "The workbook exceeds the sheet limit.")
        for formula_sheet, value_sheet in zip(formulas_book.worksheets, values_book.worksheets):
            rows: list[list] = []
            provenance: list[dict] = []
            for row_number, (formula_row, value_row) in enumerate(
                zip_longest(
                    formula_sheet.iter_rows(),
                    value_sheet.iter_rows(),
                    fillvalue=(),
                ),
                start=1,
            ):
                if row_number > max_rows:
                    raise DocumentProcessingError("SPREADSHEET_ROW_LIMIT", "The XLSX sheet exceeds the row limit.")
                if len(formula_row) > max_columns:
                    raise DocumentProcessingError("SPREADSHEET_COLUMN_LIMIT", "The XLSX sheet exceeds the column limit.")
                values = []
                cell_metadata = []
                for formula_cell, value_cell in zip(formula_row, value_row):
                    is_formula = formula_cell.data_type == "f"
                    value = value_cell.value if value_cell is not None else None
                    if is_formula and value is None:
                        values.append(None)
                        cell_metadata.append(
                            {
                                "cell": formula_cell.coordinate,
                                "value": None,
                                "formula_result_available": False,
                            }
                        )
                    else:
                        values.append(value)
                        cell_metadata.append(
                            {
                                "cell": formula_cell.coordinate,
                                "value": _cell_text(value),
                                "formula_result_available": not is_formula or value is not None,
                            }
                        )
                rows.append(values)
                provenance.append({"row_number": row_number, "cells": cell_metadata})
            pages.append(_render_rows(value_sheet.title, rows, provenance, max_characters))
    finally:
        formulas_book.close()
        values_book.close()
    return pages


def process_xls(
    path: Path,
    max_rows: int | None = None,
    max_columns: int | None = None,
    max_characters: int | None = None,
) -> list[ProcessingPage]:
    max_rows = MAX_SPREADSHEET_ROWS if max_rows is None else max_rows
    max_columns = MAX_SPREADSHEET_COLUMNS if max_columns is None else max_columns
    max_characters = (
        MAX_SPREADSHEET_CHARACTERS if max_characters is None else max_characters
    )
    try:
        book = xlrd.open_workbook(path, on_demand=True, ragged_rows=True)
    except (OSError, xlrd.XLRDError) as exc:
        raise DocumentProcessingError("INVALID_XLS", "The XLS workbook could not be opened.") from exc
    pages = []
    try:
        for sheet in book.sheets():
            if sheet.nrows > max_rows:
                raise DocumentProcessingError("SPREADSHEET_ROW_LIMIT", "The XLS sheet exceeds the row limit.")
            if sheet.ncols > max_columns:
                raise DocumentProcessingError("SPREADSHEET_COLUMN_LIMIT", "The XLS sheet exceeds the column limit.")
            rows = []
            provenance = []
            for row_index in range(sheet.nrows):
                row_values = []
                cells = []
                for col_index in range(sheet.ncols):
                    cell = sheet.cell(row_index, col_index)
                    value = cell.value
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        value = xlrd.xldate.xldate_as_datetime(value, book.datemode)
                    elif cell.ctype == xlrd.XL_CELL_EMPTY:
                        value = None
                    row_values.append(value)
                    cells.append(
                        {
                            "row_number": row_index + 1,
                            "column_index": col_index + 1,
                            "value": _cell_text(value),
                        }
                    )
                rows.append(row_values)
                provenance.append({"row_number": row_index + 1, "cells": cells})
            pages.append(_render_rows(sheet.name, rows, provenance, max_characters))
    finally:
        book.release_resources()
    return pages
