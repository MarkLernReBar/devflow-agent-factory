"""Provider-agnostic model construction via optional LangChain init_chat_model."""

from __future__ import annotations

from functools import lru_cache
from typing import Any


def parse_provider_model(spec: str) -> tuple[str, str]:
    """Split ``provider:model`` into (provider, model).

    Raises:
        ValueError: if the string is not in ``provider:model`` form.
    """
    if ":" not in spec:
        raise ValueError(
            f"Model spec must be 'provider:model', got {spec!r}. "
            "Example: 'anthropic:claude-sonnet-4-6'."
        )
    provider, model = spec.split(":", 1)
    provider = provider.strip()
    model = model.strip()
    if not provider or not model:
        raise ValueError(f"Invalid provider:model spec: {spec!r}")
    return provider, model


def _init_chat_model(spec: str, **kwargs: Any) -> Any:
    try:
        from langchain.chat_models import init_chat_model
    except ImportError as exc:
        raise ImportError(
            "langchain is required for live chat model initialization; "
            'install with `pip install "devflow-agent-factory[langchain]"`.'
        ) from exc
    return init_chat_model(spec, **kwargs)


@lru_cache(maxsize=64)
def _cached_chat_model(spec: str) -> Any:
    parse_provider_model(spec)
    return _init_chat_model(spec)


def get_chat_model(spec: str, *, cache: bool = True, **kwargs: Any) -> Any:
    """Return a chat model for a ``provider:model`` string.

    Uses LangChain ``init_chat_model`` so Anthropic, OpenAI, Google, OpenRouter,
    and Ollama are swappable via YAML config alone.
    """
    if kwargs or not cache:
        parse_provider_model(spec)
        return _init_chat_model(spec, **kwargs)
    return _cached_chat_model(spec)


def clear_model_cache() -> None:
    """Clear the LRU cache of initialized models (tests / hot reload)."""
    _cached_chat_model.cache_clear()
