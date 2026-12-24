"""Stateless, text-only language model providers."""

from collections.abc import Callable
from functools import partial

from laddu.core.config import Settings

type Provider = Callable[[str], str]

INSTRUCTIONS = (
    "You are Laddu, a personal assistant. Give a direct plain-text answer suitable "
    "for speech in at most two short sentences and 40 words. If unsure, say so. "
    "You cannot perform actions, access the computer or look up live information."
)


class ModelError(Exception):
    """A safe diagnostic that may be displayed and spoken."""


def get_provider(settings: Settings) -> Provider | None:
    """Select exactly one backend without contacting it or loading a model."""
    if settings.llm_provider == "ollama":
        from laddu.llm.ollama import answer

        return answer
    if settings.llm_provider == "openai":
        from laddu.llm.openai import answer

        return partial(answer, model=settings.openai_model, key=settings.openai_api_key)
    return None
