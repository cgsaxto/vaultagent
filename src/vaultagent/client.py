"""Anthropic client factory with relay support."""
from anthropic import Anthropic

from vaultagent.config import settings


def create_anthropic_client() -> Anthropic:
    """Create an Anthropic client configured with API key and base URL.

    Supports relay/proxy services via ANTHROPIC_BASE_URL env var.
    """
    return Anthropic(
        api_key=settings.anthropic_api_key.get_secret_value(),
        base_url=settings.anthropic_base_url,
    )
