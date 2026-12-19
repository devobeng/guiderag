"""Application settings, loaded from environment variables and an optional .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime configuration. Every field can be set with a GUIDERAG_ prefixed env var."""

    model_config = SettingsConfigDict(
        env_prefix="GUIDERAG_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["local", "test", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = Field(default=False, description="Emit JSON logs (use in deployed envs).")

    api_host: str = "0.0.0.0"  # noqa: S104 - bound inside a container
    api_port: int = Field(default=8000, ge=1, le=65535)

    database_url: PostgresDsn = PostgresDsn(
        "postgresql://guiderag:guiderag@localhost:5432/guiderag"
    )
    db_pool_min_size: int = Field(default=1, ge=0)
    db_pool_max_size: int = Field(default=10, ge=1)

    anthropic_api_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, parsed once."""
    return Settings()
