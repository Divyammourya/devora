"""Shared fixtures: temp workspace, scripted provider, test client."""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from devora.ai_core.base import LLMProvider, LLMResponse, Message, ToolCall, ToolSpec
from devora.api.container import Container
from devora.config import Settings
from devora.workspace_engine.workspace import Workspace


class ScriptedProvider(LLMProvider):
    """Replays a fixed list of replies and records what it was asked."""

    name = "scripted"

    def __init__(self, replies: list[LLMResponse]) -> None:
        self.replies = list(replies)
        self.calls: list[list[Message]] = []

    async def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        *,
        temperature: float = 0.0,
    ) -> LLMResponse:
        self.calls.append(list(messages))
        if not self.replies:
            return LLMResponse(content="done")
        return self.replies.pop(0)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        workspace_root=tmp_path / "workspaces",
        model="test-model",
        api_key="",
        environment="test",
    )


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    root = tmp_path / "ws"
    root.mkdir()
    return Workspace(root)


@pytest.fixture
async def client(settings: Settings, tmp_path: Path) -> AsyncIterator:
    import httpx

    from devora.main import create_app

    provider = ScriptedProvider(
        [
            LLMResponse(
                content='{"steps": [{"title": "Create hello.py", "detail": "Write a greeting"}]}'
            ),
            LLMResponse(
                content="Writing the file.",
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="write_file",
                        arguments={"path": "hello.py", "content": "print('hi')\n"},
                    )
                ],
            ),
            LLMResponse(content="Created hello.py."),
            LLMResponse(content="Report: created hello.py."),
        ]
    )
    container = Container(settings, provider=provider)
    app = create_app(settings, container)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
