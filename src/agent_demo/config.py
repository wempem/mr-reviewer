from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Env-driven settings. Every field maps to an ``AGENT_<UPPER>`` env var,
    except the API keys, which also accept the vendors' conventional names
    (e.g. ``XAI_API_KEY``)."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="AGENT_", extra="ignore")

    provider: str = "xai"                # xai | bedrock | anthropic | openai
    model_id: str = "grok-4"
    region: str = "us-west-2"            # bedrock only
    temperature: float = 0.3
    max_tokens: int = 4096

    prompt_name: str = "system"
    prompt_version: str = "latest"

    enable_mcp: bool = True
    enable_tracing: bool = False
    log_level: str = "INFO"

    # Checked-out repo the review agent may read for context (optional).
    repo_root: str | None = None
    # Reviewer persona: tech-lead | security | ethos (see review/personas.py).
    review_persona: str = "tech-lead"

    # xAI (Grok) — OpenAI-compatible endpoint.
    xai_base_url: str = "https://api.x.ai/v1"
    xai_api_key: str | None = Field(
        default=None, validation_alias=AliasChoices("AGENT_XAI_API_KEY", "XAI_API_KEY")
    )
    anthropic_api_key: str | None = Field(
        default=None, validation_alias=AliasChoices("AGENT_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY")
    )
    openai_api_key: str | None = Field(
        default=None, validation_alias=AliasChoices("AGENT_OPENAI_API_KEY", "OPENAI_API_KEY")
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
