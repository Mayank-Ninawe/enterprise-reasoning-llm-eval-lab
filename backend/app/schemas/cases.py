from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field

from .common import StrictModel

CaseStatus = Literal["draft", "submitted", "awaiting_analysis"]


class ClaimInput(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    requester_name: str = Field(min_length=1, max_length=160)
    merchant: str = Field(min_length=1, max_length=160)
    category: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    expense_date: date
    description: str | None = Field(default=None, max_length=2000)


class CaseCreate(ClaimInput):
    pass


class CaseUpdate(StrictModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    requester_name: str | None = Field(default=None, min_length=1, max_length=160)
    merchant: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    expense_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)
    version: int = Field(ge=1)


class ClaimResponse(StrictModel):
    requester_name: str
    merchant: str
    category: str
    amount: Decimal
    currency: str
    expense_date: date
    description: str | None


class DocumentSummary(StrictModel):
    id: UUID
    safe_display_filename: str
    category: str
    file_size_bytes: int
    malware_scan_status: str
    created_at: datetime


class CaseEventResponse(StrictModel):
    event_type: str
    created_at: datetime
    actor_subject_id: str


class CaseResponse(StrictModel):
    id: UUID
    case_number: str
    title: str
    status: CaseStatus
    created_at: datetime
    updated_at: datetime
    version: int
    claim: ClaimResponse
    documents: list[DocumentSummary] = Field(default_factory=list)
    events: list[CaseEventResponse] = Field(default_factory=list)


class CaseListItem(StrictModel):
    id: UUID
    case_number: str
    title: str
    status: CaseStatus
    created_at: datetime
    updated_at: datetime
    claim: ClaimResponse