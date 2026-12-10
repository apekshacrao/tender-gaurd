# Owner: Shared | Module: Backend
from contextlib import asynccontextmanager
import logging
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings
from app.database.init_db import init_db
from app.shared.exceptions import register_exception_handlers
from app.shared.schemas import APIResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize database metadata on startup."""
    try:
        init_db()
    except Exception as exc:  # pragma: no cover - allows app boot before DB is ready
        logger.warning("Database initialization deferred: %s", exc)
    yield


def create_app() -> FastAPI:
    """Create and configure the TenderGuard FastAPI application."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version="0.1.0",
        description="AI-assisted public procurement integrity and anti-corruption platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @app.get("/health", tags=["Health"], response_model=APIResponse[dict[str, str]])
    def health_check() -> APIResponse[dict[str, str]]:
        """Liveness probe endpoint."""
        return APIResponse.ok(data={"status": "healthy"}, message="TenderGuard API is running")

    return app


app = create_app()
