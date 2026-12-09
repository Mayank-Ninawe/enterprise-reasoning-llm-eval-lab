from typing import Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DataResponse(BaseModel, Generic[T]):
    data: T


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int


class PageResponse(BaseModel, Generic[T]):
    data: list[T]
    meta: PageMeta


class ErrorResponse(BaseModel):
    code: str
    message: str
    request_id: str


class IdModel(BaseModel):
    id: UUID