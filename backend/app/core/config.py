# Owner: Shared | Module: Core
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    PROJECT_NAME: str = "TenderGuard"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str = "sqlite:///./tenderguard_dev.db"
    SECRET_KEY: str = "tenderguard-dev-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    STORAGE_PATH: str = "../storage"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    ANALYTICAL_DATA_DIR: Optional[str] = None
    STAGE3_FEATURE_VERSION: str = "v1"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_postgres_scheme(cls, value: str) -> str:
        """Route bare postgresql:// URLs (e.g. Supabase URIs) to the installed psycopg2 driver."""
        if isinstance(value, str) and value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg2://", 1)
        return value

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
