"""Shared response/pagination schemas."""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorItem(BaseModel):
    field: str | None = None
    message: str


class Envelope(BaseModel, Generic[T]):
    """Standard response envelope documented in OpenAPI."""

    data: T | None = None
    meta: dict[str, Any] | None = None
    errors: list[ErrorItem] | None = None
    message: str = "Success"


class PageMeta(BaseModel):
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)
    total_pages: int = Field(ge=0)
