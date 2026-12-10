"""Validated application settings loaded from environment variables and `.env`."""

import logging
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Shared runtime settings with a stable `MUSEGRAPH_` environment prefix."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="MUSEGRAPH_",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    log_json: bool = True
    catalog_path: Path = Path("data/processed/catalog.duckdb")
    cors_origins: str = "http://localhost:3000"
    planner_url: str = ""
    planner_model: str = "qwen3-0.6b"
    planner_api_key: SecretStr | None = None

    @property
    def cors_origin_list(self) -> list[str]:
        """Return normalized configured browser origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Normalize and validate standard library logging levels."""
        normalized = value.upper()
        if normalized not in logging.getLevelNamesMapping():
            msg = f"Unknown log level: {value}"
            raise ValueError(msg)
        return normalized
