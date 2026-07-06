from ..config import Settings


def build_model(settings: Settings):
    """Build a Strands model client for the configured provider.

    xAI (Grok) has no dedicated Strands provider, but its API is
    OpenAI-compatible — so we point the OpenAI client at ``api.x.ai`` via
    ``base_url``. That is all it takes to run Grok models through Strands.
    """
    p = settings.provider.lower()

    if p == "xai":
        from strands.models.openai import OpenAIModel

        return OpenAIModel(
            client_args={
                "api_key": settings.xai_api_key,
                "base_url": settings.xai_base_url,
            },
            model_id=settings.model_id,
            params={"temperature": settings.temperature, "max_tokens": settings.max_tokens},
        )

    if p == "openai":
        from strands.models.openai import OpenAIModel

        return OpenAIModel(
            client_args={"api_key": settings.openai_api_key},
            model_id=settings.model_id,
            params={"temperature": settings.temperature, "max_tokens": settings.max_tokens},
        )

    if p == "bedrock":
        from strands.models import BedrockModel

        return BedrockModel(
            model_id=settings.model_id,
            region_name=settings.region,
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )

    if p == "anthropic":
        from strands.models.anthropic import AnthropicModel

        return AnthropicModel(
            client_args={"api_key": settings.anthropic_api_key},
            model_id=settings.model_id,
            max_tokens=settings.max_tokens,
            params={"temperature": settings.temperature},
        )

    raise ValueError(f"Unknown provider: {settings.provider!r}")
