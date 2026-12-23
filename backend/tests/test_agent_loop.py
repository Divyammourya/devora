"""The agent loop: phases, tool dispatch, verification and reporting."""

from __future__ import annotations

from devora.agent_engine.events import EventBus
from devora.agent_engine.orchestrator import AgentOrchestrator
from devora.ai_core.base import LLMResponse, ToolCall
from devora.project_intelligence.indexer import ProjectIndexer
from devora.schemas.common import TaskStatus
from devora.testing_engine.runner import TestingEngine
from devora.tools.registry import build_default_registry
from tests.conftest import ScriptedProvider


def build(workspace, replies):
    provider = ScriptedProvider(replies)
    runner_tools = build_default_registry(workspace)
    orchestrator = AgentOrchestrator(
        provider=provider,
        tools=runner_tools,
        indexer=ProjectIndexer(workspace),
        testing=TestingEngine(workspace.root),
        events=EventBus(),
        max_steps=5,
    )
    return orchestrator, provider


async def test_loop_creates_file_and_reports(workspace):
    orchestrator, _provider = build(
        workspace,
        [
            LLMResponse(content='{"steps": [{"title": "Create hello.py"}]}'),
            LLMResponse(
                content="Writing file.",
                tool_calls=[
                    ToolCall(
                        id="c1",
                        name="write_file",
                        arguments={"path": "hello.py", "content": "print('hi')\n"},
                    )
                ],
            ),
            LLMResponse(content="File created."),
            LLMResponse(content="Report: hello.py created, no tests present."),
        ],
    )
    result = await orchestrator.run(task_id=1, goal="Create hello.py")

    assert result.status is TaskStatus.COMPLETED
    assert (workspace.root / "hello.py").read_text() == "print('hi')\n"
    assert result.plan[0].title == "Create hello.py"
    assert "Report:" in result.report
    phases = [event.phase for event in result.events]
    for phase in ("understand", "plan", "execute", "verify", "report"):
        assert phase in phases
    assert any(e.type == "tool_result" and e.payload.get("status") == "ok" for e in result.events)


async def test_loop_stops_at_step_budget(workspace):
    replies = [LLMResponse(content='{"steps": [{"title": "Loop"}]}')]
    replies += [
        LLMResponse(
            content="again",
            tool_calls=[ToolCall(id=f"c{i}", name="list_files", arguments={})],
        )
        for i in range(10)
    ]
    orchestrator, _ = build(workspace, replies)
    result = await orchestrator.run(task_id=2, goal="Loop forever")
    assert result.steps_used <= 5
    assert result.status is TaskStatus.INCOMPLETE


async def test_blocked_tool_is_reported_not_executed(workspace):
    class DenyAll:
        async def request(self, task_id, tool_name, arguments):
            return False

    replies = [
        LLMResponse(content='{"steps": [{"title": "Commit"}]}'),
        LLMResponse(
            content="committing",
            tool_calls=[ToolCall(id="c1", name="git_commit", arguments={"message": "x"})],
        ),
        LLMResponse(content="could not commit"),
        LLMResponse(content="Report: commit blocked by approval gate."),
    ]
    provider = ScriptedProvider(replies)
    orchestrator = AgentOrchestrator(
        provider=provider,
        tools=build_default_registry(workspace),
        indexer=ProjectIndexer(workspace),
        testing=TestingEngine(workspace.root),
        events=EventBus(),
        approvals=DenyAll(),
        max_steps=5,
    )
    result = await orchestrator.run(task_id=3, goal="Commit everything")
    blocked = [e for e in result.events if e.type == "tool_result"]
    assert blocked and blocked[0].payload["status"] == "blocked"
    assert not (workspace.root / ".git").exists()


async def test_provider_error_marks_run_failed(workspace):
    from devora.ai_core.base import ProviderError

    class Boom(ScriptedProvider):
        async def complete(self, messages, tools=None, *, temperature=0.0):
            raise ProviderError("Provider returned 401: bad key", status_code=401)

    orchestrator = AgentOrchestrator(
        provider=Boom([]),
        tools=build_default_registry(workspace),
        indexer=ProjectIndexer(workspace),
        testing=TestingEngine(workspace.root),
        events=EventBus(),
    )
    result = await orchestrator.run(task_id=4, goal="Anything")
    assert result.status is TaskStatus.FAILED
    assert "401" in result.report
    assert any(e.type == "error" for e in result.events)


async def test_verification_runs_real_suite(workspace):
    workspace.write_text("tests/test_sample.py", "def test_ok():\n    assert 1 + 1 == 2\n")
    workspace.write_text("pytest.ini", "[pytest]\n")
    replies = [
        LLMResponse(content='{"steps": [{"title": "Check"}]}'),
        LLMResponse(content="nothing to do"),
        LLMResponse(content="Report: verified."),
    ]
    orchestrator, _ = build(workspace, replies)
    result = await orchestrator.run(task_id=5, goal="Verify")
    assert any("PASSED" in line for line in result.events[-1].detail) or any(
        "PASSED" in e.detail for e in result.events
    )
