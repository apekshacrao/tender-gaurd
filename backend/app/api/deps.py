# Owner: Shared | Module: API
from dataclasses import dataclass

from fastapi import Query

from app.core.dependencies import get_current_user_id, get_db


@dataclass
class PaginationParams:
    """Standard pagination query parameters."""

    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def get_pagination(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
) -> PaginationParams:
    """FastAPI dependency returning validated pagination parameters."""
    return PaginationParams(page=page, page_size=page_size)


__all__ = ["get_db", "get_current_user_id", "PaginationParams", "get_pagination"]
