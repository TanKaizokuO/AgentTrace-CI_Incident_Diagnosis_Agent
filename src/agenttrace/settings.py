"""Typed settings, read from the environment and an optional `.env` file."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Defaults match the local Compose stack. Override with `AGENTTRACE_*` variables."""

    model_config = SettingsConfigDict(env_prefix="AGENTTRACE_", env_file=".env", extra="ignore")

    database_url: str = "postgresql://agenttrace:agenttrace@127.0.0.1:55432/agenttrace"
    redis_url: str = "redis://127.0.0.1:56379/0"
    langfuse_host: str = "http://localhost:3100"
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
