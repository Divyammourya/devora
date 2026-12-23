"""Provider registry: names map to factories, so providers stay swappable."""

from __future__ import annotations

from collections.abc import Callable

from devora.ai_core.base import LLMProvider, ProviderError
from devora.ai_core.openai_provider import OpenAICompatibleProvider
from devora.config import Settings

ProviderFactory = Callable[[Settings], LLMProvider]

_FACTORIES: dict[str, ProviderFactory] = {}


def register(name: str, factory: ProviderFactory) -> None:
    """Register (or replace) a provider factory."""
    _FACTORIES[name] = factory


def available() -> list[str]:
    return sorted(_FACTORIES)


def build_provider(settings: Settings) -> LLMProvider:
    """Instantiate the provider named in settings."""
    try:
        factory = _FACTORIES[settings.provider]
    except KeyError as exc:
        raise ProviderError(
            f"Unknown provider {settings.provider!r}. Available: {available()}"
        ) from exc
    return factory(settings)


register(
    "openai_compatible",
    lambda s: OpenAICompatibleProvider(
        base_url=s.api_base_url, model=s.model, api_key=s.api_key
    ),
)
