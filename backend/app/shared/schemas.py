# Owner: Shared | Module: Shared
from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ErrorDetail(BaseModel):
    """Standardized error payload included in failed API responses."""

    code: str
    message: str
    details: Optional[Any] = None


class APIResponse(BaseModel, Generic[T]):
    """Standard API response envelope returned by all TenderGuard endpoints."""

    success: bool = True
    message: str = "OK"
    data: Optional[T] = None
    error: Optional[ErrorDetail] = None

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def ok(cls, data: Optional[T] = None, message: str = "OK") -> "APIResponse[T]":
        """Construct a successful API response."""
        return cls(success=True, message=message, data=data, error=None)

    @classmethod
    def fail(
        cls,
        message: str,
        code: str = "ERROR",
        details: Optional[Any] = None,
    ) -> "APIResponse[None]":
        """Construct an error API response."""
        return cls(
            success=False,
            message=message,
            data=None,
            error=ErrorDetail(code=code, message=message, details=details),
        )


class PaginatedResponse(BaseModel, Generic[T]):
    """Paginated collection container used inside APIResponse.data."""

    items: list[T]
    total: int
    page: int
    page_size: int
