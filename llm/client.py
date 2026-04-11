"""Pluggable LLM client layer.

Not in CLAUDE.md §3.1, but added so agents can be unit-tested without a
real Anthropic key. ``AnthropicClient`` is the real implementation;
``StubLLMClient`` returns canned responses from a registry keyed on the
(agent_name, step_index) tuple.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class LLMMessage:
    role: str        # "system", "user", "assistant"
    content: str


@dataclass
class LLMResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    raw: Any = None
    stop_reason: Optional[str] = None
    extra: dict[str, Any] = field(default_factory=dict)


class LLMClient(ABC):
    @abstractmethod
    def complete(
        self,
        *,
        model: str,
        messages: list[LLMMessage],
        max_tokens: int = 4096,
        temperature: float = 0.2,
        system: Optional[str] = None,
    ) -> LLMResponse:
        raise NotImplementedError


# --- Anthropic real client ----------------------------------------------------

class AnthropicClient(LLMClient):
    """Thin wrapper around the anthropic SDK."""

    def __init__(self, api_key: Optional[str] = None) -> None:
        try:
            import anthropic  # type: ignore
        except ImportError as e:  # pragma: no cover - import-time failure
            raise RuntimeError(
                "anthropic SDK not installed. `pip install anthropic` or use StubLLMClient."
            ) from e

        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set. Export it or construct AnthropicClient(api_key=...)."
            )
        self._sdk = anthropic
        self._client = anthropic.Anthropic(api_key=key)

    def complete(
        self,
        *,
        model: str,
        messages: list[LLMMessage],
        max_tokens: int = 4096,
        temperature: float = 0.2,
        system: Optional[str] = None,
    ) -> LLMResponse:
        sdk_messages = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        if system is None:
            system_msgs = [m.content for m in messages if m.role == "system"]
            system = "\n\n".join(system_msgs) if system_msgs else None

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": sdk_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system:
            kwargs["system"] = system

        resp = self._client.messages.create(**kwargs)
        text_parts = [
            getattr(block, "text", "") for block in resp.content if getattr(block, "type", "") == "text"
        ]
        usage = getattr(resp, "usage", None)
        return LLMResponse(
            text="".join(text_parts),
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            raw=resp,
            stop_reason=getattr(resp, "stop_reason", None),
        )


# --- Stub client for tests / offline runs ------------------------------------

class StubLLMClient(LLMClient):
    """Returns canned responses from a dict keyed on ``(model, pattern)``.

    Used by tests and by the gateway when ``ANTHROPIC_API_KEY`` is unset.
    The default response is a harmless echo so that agents degrade gracefully.
    """

    def __init__(self, responses: Optional[dict[str, str]] = None) -> None:
        self._responses: dict[str, str] = dict(responses or {})
        self.call_log: list[dict[str, Any]] = []

    def register(self, key: str, text: str) -> None:
        self._responses[key] = text

    def complete(
        self,
        *,
        model: str,
        messages: list[LLMMessage],
        max_tokens: int = 4096,
        temperature: float = 0.2,
        system: Optional[str] = None,
    ) -> LLMResponse:
        self.call_log.append(
            {"model": model, "messages": [m.__dict__ for m in messages], "system": system}
        )
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        for key, text in self._responses.items():
            if key in last_user:
                return LLMResponse(text=text, input_tokens=len(last_user), output_tokens=len(text))
        default = self._responses.get("__default__", "OK")
        return LLMResponse(text=default, input_tokens=len(last_user), output_tokens=len(default))
