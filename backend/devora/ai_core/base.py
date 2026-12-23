"""Provider-independent contracts for the AI Core.

Nothing above this layer imports a vendor SDK: engines talk to ``LLMProvider``
only, so swapping providers is a config change.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["system", "user", "assistant", "tool"]


class ProviderError(RuntimeError):
    """Raised when a model provider rejects a request.

    Carries the provider's own status and message so callers can surface them
    verbatim instead of guessing at a cause.
    """

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(slots=True)
class Message:
    """One conversation turn, in provider-neutral form.

    ``tool_calls`` is set on assistant turns that requested tools, and
    ``tool_call_id`` on the tool turns that answer them, so the transcript
    round-trips through any OpenAI-compatible endpoint.
    """

    role: Role
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.name:
            data["name"] = self.name
        if self.tool_call_id:
            data["tool_call_id"] = self.tool_call_id
        if self.tool_calls:
            data["tool_calls"] = [
                {
                    "id": call.id,
                    **({"extra_content": call.extra} if call.extra else {}),
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments, default=str),
                    },
                }
                for call in self.tool_calls
            ]
        return data


@dataclass(slots=True)
class ToolCall:
    """A model's request to run a tool."""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] | None = None


@dataclass(slots=True)
class ToolSpec:
    """JSON-schema description of a tool exposed to the model."""

    name: str
    description: str
    parameters: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass(slots=True)
class LLMResponse:
    """A model reply: text and/or tool calls."""

    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict[str, int] = field(default_factory=dict)


class LLMProvider(ABC):
    """Minimal async interface every model provider implements."""

    name: str = "provider"

    @abstractmethod
    async def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        *,
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Return the model's next reply for ``messages``."""
