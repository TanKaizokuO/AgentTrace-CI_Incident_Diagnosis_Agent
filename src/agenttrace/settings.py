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

    # Limits of one triage run.
    max_tool_rounds: int = 4
    max_tokens: int = 60_000
    max_inr: float | None = None
    inr_per_usd: float = 95.56
    tool_timeout_s: float = 20.0
    tool_attempts: int = 3

    # Claude Code, for local runs on the owner's subscription.
    claude_model: str = "sonnet"
    claude_timeout_s: float = 180.0
