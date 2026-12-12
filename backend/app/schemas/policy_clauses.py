from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from .common import StrictModel


class PolicyClauseCreate(StrictModel):
    clause_code: str = Field(min_length=1, max_length=80)
    title: str | None = Field(default=None, max_length=200)
    source_document_id: UUID
    extraction_id: UUID | None = None
    processing_job_id: UUID | None = None
    page_number: int | None = Field(default=None, ge=1)
    sheet_name: str | None = Field(default=None, max_length=160)
    cell_reference: str | None = Field(default=None, max_length=40)
    character_start: int | None = Field(default=None, ge=0)
    character_end: int | None = Field(default=None, ge=0)
    excerpt: str = Field(min_length=1, max_length=10000)


class PolicyClauseResponse(StrictModel):
    id: UUID
    clause_code: str
    title: str | None
    source_document_id: UUID
    extraction_id: UUID | None
    processing_job_id: UUID | None
    document_checksum: str
    page_number: int | None
    sheet_name: str | None
    cell_reference: str | None
    character_start: int | None
    character_end: int | None
    excerpt: str
    excerpt_hash: str
    source_snapshot_hash: str
    created_at: datetime
    updated_at: datetime


class PolicyRuleClauseLink(StrictModel):
    rule_id: UUID
    clause_id: UUID
    link_role: Literal["supporting", "exception", "scope"] = "supporting"
