# Owner: Chinmay | Module: Tender
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class TenderModuleSettings(BaseSettings):
    """Module-scoped server settings for Tender Intelligence and synthetic data safety."""

    allow_synthetic: bool = False
    min_benchmark_sample_size: int = Field(default=2, ge=1, le=100)

    model_config = SettingsConfigDict(
        env_prefix="TENDER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_tender_settings() -> TenderModuleSettings:
    """Return cached Tender module settings."""
    return TenderModuleSettings()
