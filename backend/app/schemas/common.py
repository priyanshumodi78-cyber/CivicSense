"""Shared Pydantic response schemas."""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Standard paginated list envelope."""

    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class MessageResponse(BaseModel):
    """Simple confirmation response payload."""

    message: str


class ErrorDetail(BaseModel):
    """Inner error structure returned by exception handlers."""

    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    error: ErrorDetail
