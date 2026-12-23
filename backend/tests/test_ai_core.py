"""Provider parsing and context trimming."""

from __future__ import annotations

import pytest

from devora.ai_core.base import Message, ProviderError, ToolSpec
from devora.ai_core.context import ContextManager, estimate_tokens
from devora.ai_core.openai_provider import OpenAICompatibleProvider


def test_parse_tool_calls():
    body = {
        "choices": [
            {
                "message": {
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_9",
                            "function": {"name": "read_file", "arguments": '{"path": "a.py"}'},
                        }
                    ],
                },
                "finish_reason": "tool_calls",
            }
        ],
        "usage": {"total_tokens": 42},
    }
    parsed = OpenAICompatibleProvider._parse(body)
    assert parsed.tool_calls[0].name == "read_file"
    assert parsed.tool_calls[0].arguments == {"path": "a.py"}
    assert parsed.usage["total_tokens"] == 42


def test_parse_rejects_empty_choices():
    with pytest.raises(ProviderError):
        OpenAICompatibleProvider._parse({"choices": []})


def test_provider_requires_model():
    with pytest.raises(ProviderError):
        OpenAICompatibleProvider(base_url="http://x", model="", api_key="")


def test_message_serialises_tool_calls():
    from devora.ai_core.base import ToolCall

    message = Message(
        role="assistant",
        content="",
        tool_calls=[ToolCall(id="c1", name="list_files", arguments={"pattern": "*.py"})],
    )
    data = message.to_dict()
    assert data["tool_calls"][0]["function"]["name"] == "list_files"
    assert data["tool_calls"][0]["id"] == "c1"


def test_context_manager_trims_oldest_turns():
    manager = ContextManager(max_tokens=60)
    messages = [Message(role="system", content="sys")]
    messages += [Message(role="user", content="x" * 40) for _ in range(6)]
    fitted = manager.fit(messages)
    assert estimate_tokens(fitted) <= 60
    assert fitted[0].role == "system"
    assert len(fitted) < len(messages)
    assert any("omitted" in m.content for m in fitted)


def test_context_manager_truncates_a_single_huge_turn():
    manager = ContextManager(max_tokens=40)
    messages = [Message(role="user", content="y" * 10_000)]
    fitted = manager.fit(messages)
    assert estimate_tokens(fitted) <= 40
    assert fitted[-1].content.endswith("[truncated to fit context]")


def test_context_manager_leaves_short_conversations_alone():
    manager = ContextManager(max_tokens=1000)
    messages = [Message(role="user", content="short")]
    assert manager.fit(messages) == messages


def test_tool_spec_serialises():
    spec = ToolSpec(name="t", description="d", parameters={"type": "object"})
    assert spec.to_dict()["function"]["name"] == "t"
