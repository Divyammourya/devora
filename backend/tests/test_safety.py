"""Sandbox command line, approvals, origins, trimming, status and symbols."""

from __future__ import annotations

import asyncio

import pytest

from devora.agent_engine.approvals import InteractiveGate
from devora.agent_engine.events import EventBus
from devora.ai_core.base import LLMResponse, Message, ToolCall
from devora.ai_core.context import ContextManager
from devora.api.container import Container
from devora.db.base import init_db, session_scope
from devora.db.models import Approval
from devora.execution_engine.docker_runner import DockerRunner
from devora.execution_engine.runner import CommandRunner
from devora.project_intelligence.symbols import find_symbol, search_code
from devora.schemas.common import TaskStatus
from devora.security.policy import SecurityError
from tests.test_agent_loop import build


def test_docker_is_the_default_and_isolated(settings, workspace):
    runner = Container(settings).runner(workspace.root)
    assert isinstance(runner, DockerRunner)
    command = " ".join(runner._wrap(["pytest"], "n"))
    for flag in ("--network none", "--read-only", "--cap-drop ALL", "--pull never"):
        assert flag in command


async def test_host_runner_hides_secrets(workspace, monkeypatch):
    monkeypatch.setenv("DEVORA_API_KEY", "FAKE-KEY")
    workspace.write_text("env.py", "import os\nprint(os.environ.get('DEVORA_API_KEY'))\n")
    result = await CommandRunner(workspace.root).run("python3 env.py")
    assert result.stdout.strip() == "None"


@pytest.mark.parametrize("approve", [True, False])
async def test_gate_waits_for_decision(tmp_path, approve):
    init_db(f"sqlite:///{tmp_path / 'a.db'}")
    events = EventBus()
    queue = events.subscribe(1)
    gate = InteractiveGate(events, timeout=5)
    waiting = asyncio.create_task(gate.request(1, "run_command", {"command": "ls"}))
    approval_id = (await queue.get()).payload["approval_id"]
    assert not waiting.done()
    assert not gate.resolve(2, approval_id, True)  # wrong task
    assert gate.resolve(1, approval_id, approve)
    assert await waiting is approve
    with session_scope() as session:
        assert session.get(Approval, approval_id).status == (
            "approved" if approve else "rejected"
        )


async def test_gate_timeout_denies(tmp_path):
    init_db(f"sqlite:///{tmp_path / 'b.db'}")
    gate = InteractiveGate(EventBus(), timeout=0.05)
    assert await gate.request(1, "run_command", {}) is False


async def test_foreign_origin_is_refused(client):
    response = await client.post(
        "/api/tasks/1/approvals/1?approve=true", headers={"Origin": "https://evil.example"}
    )
    assert response.status_code == 403


@pytest.mark.parametrize("limit", [60, 150, 400, 900])
def test_trimming_keeps_tool_pairs_and_goal(limit):
    messages = [Message("system", "s"), Message("user", "goal")]
    for i in range(4):
        call = ToolCall(str(i), "read_file", {"path": "a"})
        messages += [
            Message("assistant", "", tool_calls=[call]),
            Message("tool", "A" * 800, tool_call_id=str(i)),
        ]
    fitted = ContextManager(limit).fit(messages)
    requested = {c.id for m in fitted for c in m.tool_calls}
    answered = {m.tool_call_id for m in fitted if m.role == "tool"}
    assert requested == answered and "3" in answered
    assert any(m.content == "goal" for m in fitted)


async def test_failing_tests_mark_task_failed(workspace):
    workspace.write_text("tests/test_bad.py", "def test_bad():\n    assert False\n")
    orchestrator, _ = build(
        workspace,
        [LLMResponse(content="plan"), LLMResponse(content="done"), LLMResponse(content="r")],
    )
    result = await orchestrator.run(task_id=9, goal="x")
    assert result.status is TaskStatus.FAILED


def test_symbol_and_text_search(workspace):
    workspace.write_text("pkg/m.py", "class A:\n    def go(self):\n        return 1\n")
    assert find_symbol(workspace, "go")[0] == {
        "name": "A.go", "file": "pkg/m.py", "line": 2, "end_line": 3
    }
    assert search_code(workspace, "return 1")[0]["line"] == 3


def test_git_dir_and_symlinks_are_protected(workspace, tmp_path):
    with pytest.raises(SecurityError):
        workspace.write_text(".git/hooks/pre-commit", "x")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    (workspace.root / "link.txt").symlink_to(outside)
    assert workspace.list_files() == []
    assert workspace.tree() == []
