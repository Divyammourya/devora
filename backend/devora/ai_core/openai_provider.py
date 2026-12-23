"""OpenAI-compatible chat-completions provider.

Works with any endpoint that speaks the same wire format; the base URL, model
id and key all come from settings, never from code.
"""

from __future__ import annotations

import json
import logging

import httpx

from devora.ai_core.base import LLMProvider, LLMResponse, Message, ProviderError, ToolCall, ToolSpec

logger = logging.getLogger(__name__)


class OpenAICompatibleProvider(LLMProvider):
    """Async chat-completions client with tool-calling support."""

    name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        timeout: float = 120.0,
    ) -> None:
        if not model:
            raise ProviderError(
                "No model configured. Set DEVORA_MODEL to the model id your provider exposes."
            )
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout

    async def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        *,
        temperature: float = 0.0,
    ) -> LLMResponse:
        payload: dict = {
            "model": self._model,
            "messages": [m.to_dict() for m in messages],
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = [t.to_dict() for t in tools]
            payload["tool_choice"] = "auto"

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/chat/completions", json=payload, headers=headers
                )
        except httpx.HTTPError as exc:  # network-level failure
            raise ProviderError(f"Provider request failed: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Provider returned {response.status_code}: {response.text[:800]}",
                status_code=response.status_code,
            )

        return self._parse(response.json())

    @staticmethod
    def _parse(body: dict) -> LLMResponse:
        choices = body.get("choices") or []
        if not choices:
            raise ProviderError("Provider returned no choices.")
        choice = choices[0]
        message = choice.get("message") or {}
        tool_calls: list[ToolCall] = []
        for raw in message.get("tool_calls") or []:
            function = raw.get("function") or {}
            raw_args = function.get("arguments") or "{}"
            try:
                arguments = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except json.JSONDecodeError:
                logger.warning("Tool call %s had non-JSON arguments", function.get("name"))
                arguments = {"_raw": raw_args}
            tool_calls.append(
                ToolCall(
                    id=raw.get("id") or f"call_{len(tool_calls)}",
                    name=function.get("name", ""),
                    arguments=arguments,
                    extra=raw.get("extra_content"),
                )
            )
        return LLMResponse(
            content=message.get("content") or "",
            tool_calls=tool_calls,
            finish_reason=choice.get("finish_reason") or "stop",
            usage=body.get("usage") or {},
        )
