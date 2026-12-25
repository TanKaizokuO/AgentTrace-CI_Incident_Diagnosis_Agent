"""Typed settings, read from the environment and an optional `.env` file."""

from pydantic import Field, SecretStr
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

    # The cache in front of the model, used with --cache. Similar prompts count from this cosine
    # up; leave it out to reuse only identical prompts.
    cache_threshold: float | None = Field(default=None, gt=0, le=1)
    cache_ttl_s: int = Field(default=7 * 24 * 3600, gt=0)

    # Claude Code, for local runs on the owner's subscription.
    claude_model: str = "sonnet"
    claude_timeout_s: float = 180.0

    # The HTTP API. With api_replay it answers from saved replies and needs no model.
    api_bind: str = "127.0.0.1"
    api_port: int = 8090
    api_hosts: list[str] = ["localhost", "127.0.0.1"]
    api_queue: int = Field(default=20, gt=0)
    api_replay: bool = False
    api_cache: bool = False
