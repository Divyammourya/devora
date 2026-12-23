"""The agent loop.

Understand → Plan → Execute → Observe → Verify → Report, with every step
bounded, streamed as events and recorded honestly in the final report.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field

from devora.agent_engine.approvals import ApprovalGate, AutoApproveGate
from devora.agent_engine.events import EventBus
from devora.agent_engine.prompts import PLANNER_PROMPT, REPORTER_PROMPT, SYSTEM_PROMPT
from devora.agent_engine.state import AgentState
from devora.ai_core.base import LLMProvider, Message, ProviderError, ToolCall
from devora.ai_core.context import ContextManager
from devora.project_intelligence.indexer import ProjectIndexer
from devora.schemas.common import AgentPhase, TaskStatus
from devora.schemas.task import AgentEvent, PlanStep, RunResult
from devora.testing_engine.runner import TestingEngine
from devora.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class AgentOrchestrator:
    """Runs one task end to end."""

    provider: LLMProvider
    tools: ToolRegistry
    indexer: ProjectIndexer
    testing: TestingEngine
    events: EventBus = field(default_factory=EventBus)
    context: ContextManager = field(default_factory=ContextManager)
    approvals: ApprovalGate = field(default_factory=AutoApproveGate)
    max_steps: int = 12
    temperature: float = 0.0

    # -- public API ---------------------------------------------------------
    async def run(self, task_id: int, goal: str) -> RunResult:
        """Execute the full loop for ``goal`` and return the outcome."""
        state = AgentState(task_id=task_id, goal=goal)
        collected: list[AgentEvent] = []

        def emit(phase: AgentPhase, kind: str, detail: str = "", **payload) -> AgentEvent:
            event = AgentEvent(
                task_id=task_id,
                phase=phase.value,
                type=kind,
                detail=detail,
                payload=payload,
            )
            collected.append(event)
            self.events.publish(event)
            return event

        try:
            # 1. UNDERSTAND ------------------------------------------------
            state.advance(AgentPhase.UNDERSTAND)
            summary = self.indexer.summary()
            emit(AgentPhase.UNDERSTAND, "phase", "Inspecting the project.")
            emit(AgentPhase.UNDERSTAND, "thought", summary, summary=summary)
            state.messages = [
                Message(role="system", content=SYSTEM_PROMPT),
                Message(
                    role="user",
                    content=f"Goal: {goal}\n\nCurrent project state:\n{summary}",
                ),
            ]

            # 2. PLAN ------------------------------------------------------
            state.advance(AgentPhase.PLAN)
            emit(AgentPhase.PLAN, "phase", "Drafting a plan.")
            state.plan = await self._plan(state)
            emit(
                AgentPhase.PLAN,
                "message",
                f"{len(state.plan)} step(s) planned.",
                plan=[step.model_dump() for step in state.plan],
            )

            # 3. EXECUTE + 4. OBSERVE -------------------------------------
            state.advance(AgentPhase.EXECUTE)
            emit(AgentPhase.EXECUTE, "phase", "Working through the plan.")
            await self._execute(state, emit)

            # 5. VERIFY ----------------------------------------------------
            state.advance(AgentPhase.VERIFY)
            emit(AgentPhase.VERIFY, "phase", "Verifying the result.")
            state.verification = await self._verify(state, emit)

            # 6. REPORT ----------------------------------------------------
            state.advance(AgentPhase.REPORT)
            emit(AgentPhase.REPORT, "phase", "Writing the report.")
            state.report = await self._report(state)
            emit(AgentPhase.REPORT, "message", state.report, report=state.report)
            emit(AgentPhase.REPORT, "done", "Run complete.")

            return RunResult(
                task_id=task_id,
                status=TaskStatus.FAILED
                if state.tests_failed
                else TaskStatus.INCOMPLETE
                if state.unfinished
                else TaskStatus.COMPLETED,
                plan=state.plan,
                report=state.report,
                steps_used=state.steps_used,
                events=collected,
            )

        except ProviderError as exc:
            message = f"Model provider error: {exc}"
            logger.warning("task %s failed: %s", task_id, message)
            emit(state.phase, "error", message)
            emit(state.phase, "done", "Run failed.")
            return RunResult(
                task_id=task_id,
                status=TaskStatus.FAILED,
                plan=state.plan,
                report=message,
                steps_used=state.steps_used,
                events=collected,
            )
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            logger.exception("task %s crashed", task_id)
            emit(state.phase, "error", message)
            emit(state.phase, "done", "Run failed.")
            return RunResult(
                task_id=task_id,
                status=TaskStatus.FAILED,
                plan=state.plan,
                report=f"Run failed: {message}",
                steps_used=state.steps_used,
                events=collected,
            )

    # -- phases -------------------------------------------------------------
    async def _plan(self, state: AgentState) -> list[PlanStep]:
        messages = [
            Message(role="system", content=SYSTEM_PROMPT),
            Message(
                role="user",
                content=f"{PLANNER_PROMPT}\n\nGoal: {state.goal}\n\n"
                f"Project state:\n{state.messages[1].content}",
            ),
        ]
        response = await self.provider.complete(messages, temperature=self.temperature)
        steps = self._parse_plan(response.content)
        if steps:
            state.messages.append(Message(role="assistant", content=response.content))
        return steps

    @staticmethod
    def _parse_plan(text: str) -> list[PlanStep]:
        """Parse a JSON plan, falling back to a single-step plan."""
        match = _JSON_BLOCK.search(text or "")
        if match:
            try:
                data = json.loads(match.group(0))
            except json.JSONDecodeError:
                data = {}
            raw_steps = data.get("steps") if isinstance(data, dict) else None
            if isinstance(raw_steps, list) and raw_steps:
                return [
                    PlanStep(
                        id=index,
                        title=str(item.get("title", f"Step {index}"))[:200]
                        if isinstance(item, dict)
                        else str(item)[:200],
                        detail=str(item.get("detail", ""))[:1000]
                        if isinstance(item, dict)
                        else "",
                    )
                    for index, item in enumerate(raw_steps, start=1)
                ]
        fallback = (text or "").strip() or "Complete the goal"
        return [PlanStep(id=1, title=fallback[:200], detail="Plan produced as prose.")]

    async def _execute(self, state: AgentState, emit) -> None:
        specs = self.tools.specs()
        while state.steps_used < self.max_steps:
            state.steps_used += 1
            messages = self.context.fit(state.messages)
            response = await self.provider.complete(
                messages, specs, temperature=self.temperature
            )

            if not response.tool_calls:
                text = response.content.strip()
                if text:
                    state.messages.append(Message(role="assistant", content=text))
                    emit(AgentPhase.EXECUTE, "message", text)
                return

            state.messages.append(
                Message(
                    role="assistant",
                    content=response.content or "",
                    tool_calls=response.tool_calls,
                )
            )

            for call in response.tool_calls:
                observation = await self._run_tool(state, call, emit)
                state.note(observation)
                state.messages.append(
                    Message(
                        role="tool",
                        content=observation,
                        name=call.name,
                        tool_call_id=call.id,
                    )
                )

        state.unfinished = True
        emit(
            AgentPhase.EXECUTE,
            "message",
            f"Stopped after the {self.max_steps}-step budget; the goal may be incomplete.",
        )

    async def _run_tool(self, state: AgentState, call: ToolCall, emit) -> str:
        """Approval-check, execute and time one tool call."""
        tool = self.tools.get(call.name)
        emit(
            AgentPhase.EXECUTE,
            "tool_call",
            f"{call.name}({json.dumps(call.arguments, default=str)[:300]})",
            tool=call.name,
            arguments=call.arguments,
        )

        if tool is None:
            observation = f"ERROR: unknown tool {call.name!r}."
            emit(AgentPhase.OBSERVE, "tool_result", observation, tool=call.name, status="error")
            return observation

        if tool.requires_approval:
            allowed = await self.approvals.request(state.task_id, call.name, call.arguments)
            if not allowed:
                state.unfinished = True
                observation = (
                    f"BLOCKED: {call.name} requires human approval and none was granted."
                )
                emit(
                    AgentPhase.OBSERVE,
                    "tool_result",
                    observation,
                    tool=call.name,
                    arguments=call.arguments,
                    status="blocked",
                )
                return observation

        started = time.monotonic()
        observation = await self.tools.invoke(call.name, call.arguments)
        duration_ms = int((time.monotonic() - started) * 1000)
        status = "error" if observation.startswith(("ERROR", "BLOCKED")) else "ok"
        emit(
            AgentPhase.OBSERVE,
            "tool_result",
            observation[:1200],
            tool=call.name,
            arguments=call.arguments,
            status=status,
            duration_ms=duration_ms,
        )
        return observation

    async def _verify(self, state: AgentState, emit) -> list[str]:
        """Run the project's tests and record what they said."""
        checks: list[str] = []
        outcome = await self.testing.run()
        if outcome is None:
            checks.append("No test suite detected; verification limited to the tool output above.")
            emit(AgentPhase.VERIFY, "message", checks[-1], verification=checks[-1])
            return checks
        state.tests_failed = not outcome.passed
        verdict = "PASSED" if outcome.passed else "FAILED"
        line = (
            f"{outcome.framework} suite {verdict} (exit {outcome.exit_code}, "
            f"{outcome.duration_ms} ms): {outcome.command}"
        )
        checks.append(line)
        emit(
            AgentPhase.VERIFY,
            "message",
            f"{line}\n{outcome.output[-2000:]}",
            verification=line,
            passed=outcome.passed,
        )
        return checks

    async def _report(self, state: AgentState) -> str:
        transcript = "\n".join(
            f"[{m.role}] {m.content[:1500]}" for m in state.messages[-12:]
        )
        messages = [
            Message(role="system", content=SYSTEM_PROMPT),
            Message(
                role="user",
                content=(
                    f"{REPORTER_PROMPT}\n\nGoal: {state.goal}\n\n"
                    f"Plan:\n"
                    + "\n".join(f"{s.id}. {s.title}" for s in state.plan)
                    + "\n\nVerification:\n"
                    + ("\n".join(state.verification) or "not run")
                    + f"\n\nTranscript:\n{transcript}"
                ),
            ),
        ]
        try:
            response = await self.provider.complete(
                messages, temperature=self.temperature
            )
            text = response.content.strip()
        except ProviderError as exc:
            return (
                f"Run finished but the report could not be generated: {exc}\n\n"
                f"Verification: {'; '.join(state.verification) or 'not run'}"
            )
        return text or "The run finished without a written report."
