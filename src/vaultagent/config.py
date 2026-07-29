"""Centralized configuration using Pydantic Settings.

All environment variables are loaded and validated here.
Import `settings` everywhere else; never read os.environ directly.
"""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # LLM API Keys — SecretStr prevents accidental logging
    anthropic_api_key: SecretStr = Field(..., description="Claude API key")
    anthropic_base_url: str = Field(
        default="https://api.anthropic.com",
        description="Anthropic API base URL (use relay if needed)"
    )
    anthropic_model: str = Field(
        default="claude-sonnet-4-6",
        description="Claude model to use"
    )
    gemini_api_key: SecretStr = Field(
        ...,
        description="Google Gemini API key for embeddings and L3 verification",
    )
    deepseek_api_key: SecretStr = Field(..., description="DeepSeek API key")
    deepseek_base_url: str = Field(
        default="https://api.example.com",
        description=(
            "DeepSeek API base URL. Concrete endpoint kept out of source; "
            "set DEEPSEEK_BASE_URL in .env (e.g. the DeepSeek OpenAI-compatible host)."
        ),
    )

    # Langfuse observability (optional — tracing fails open when absent)
    langfuse_enabled: bool = Field(
        True,
        description="Enable Langfuse tracing when both credentials are configured.",
    )
    langfuse_public_key: SecretStr | None = Field(None, description="Langfuse public key")
    langfuse_secret_key: SecretStr | None = Field(None, description="Langfuse secret key")
    langfuse_host: str = Field("https://cloud.langfuse.com", description="Langfuse host URL")

    # App config
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    json_logs: bool = Field(default=True, description="Use JSON log format (false for colored console)")
    read_file_allowed_root: Path = Field(
        default=Path("data"),
        description="Only files resolving below this directory may be read by read_file.",
    )
    system_prompt: str = Field(
        default=(
            "You are VaultAgent, a security-focused AI assistant. "
            "You have access to tools for getting the current time, doing arithmetic, "
            "and reading local files. "
            "When the user asks a question that requires a tool, use it rather than "
            "guessing or making up an answer. "
            "When you're done, reply concisely."
        ),
        description="System prompt for the agent"
    )
    prompt_cache_tools_breakpoint_enabled: bool = Field(
        default=True,
        description=(
            "Whether to add an ephemeral cache_control breakpoint to the last "
            "tool schema sent to Claude. The system-prompt breakpoint remains "
            "active regardless of this flag. Disable this to A/B test "
            "system-breakpoint-only prompt caching."
        ),
    )

    # Database
    database_url: str = Field(
        ...,
        description="PostgreSQL connection string (postgresql+asyncpg://...)"
    )
    db_echo: bool = Field(
        default=False,
        description=(
            "Echo SQL queries to stdout. Keep disabled outside explicit local "
            "debugging because bound parameters may contain user content."
        ),
    )


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor. Call this anywhere; it loads .env once."""
    return Settings()


# Convenience for simple imports: `from vaultagent.config import settings`
settings = get_settings()
