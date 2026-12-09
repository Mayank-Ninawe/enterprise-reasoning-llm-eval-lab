from datetime import datetime
from typing import Literal
from uuid import UUID

from .common import StrictModel

DocumentCategory = Literal["invoice_receipt", "expense_claim", "supporting_spreadsheet", "other"]


class DocumentResponse(StrictModel):
    id: UUID
    safe_display_filename: str
    content_type_detected: str
    file_extension: str
    file_size_bytes: int
    sha256_hash: str
    category: DocumentCategory
    storage_status: str
    malware_scan_status: str
    created_at: datetime
    processing_status: str | None = None