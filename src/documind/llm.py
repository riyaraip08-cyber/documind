"""LLM interface. Anything with `complete(system, messages) -> str` works."""

from __future__ import annotations

import os
from typing import Protocol


class LLM(Protocol):
    def complete(self, system: str, messages: list[dict]) -> str: ...


class AnthropicLLM:
    """Thin wrapper over the Anthropic Messages API. Requires `pip install documind[anthropic]`."""

    def __init__(self, model: str | None = None, max_tokens: int = 1024):
        import anthropic

        self._client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.model = model or os.environ.get("DOCUMIND_MODEL", "claude-sonnet-4-5")
        self.max_tokens = max_tokens

    def complete(self, system: str, messages: list[dict]) -> str:
        resp = self._client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=system, messages=messages, temperature=0
        )
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
