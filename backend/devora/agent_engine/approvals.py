"""Approval gates for sensitive tool calls."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Protocol

from devora.agent_engine.events import EventBus
from devora.db.base import session_scope
from devora.db.models import Approval
from devora.db.repositories import create_approval
from devora.schemas.task import AgentEvent


class ApprovalGate(Protocol):
    """Decides whether a sensitive tool may run."""

    async def request(self, task_id: int, tool_name: str, arguments: dict) -> bool:
        ...


class AutoApproveGate:
    """Development gate: allows everything, but still reports it."""

    def __init__(self, sink: Callable[[str, dict], Awaitable[None]] | None = None) -> None:
        self._sink = sink

    async def request(self, task_id: int, tool_name: str, arguments: dict) -> bool:
        if self._sink:
            await self._sink(tool_name, arguments)
        return True


class DenyByDefaultGate:
    """Production gate: refuses unless a callback explicitly allows it."""

    def __init__(
        self, decide: Callable[[int, str, dict], Awaitable[bool]] | None = None
    ) -> None:
        self._decide = decide

    async def request(self, task_id: int, tool_name: str, arguments: dict) -> bool:
        if self._decide is None:
            return False
        return await self._decide(task_id, tool_name, arguments)


class InteractiveGate:
    """Pauses the run until a person approves or rejects. No answer means no."""

    def __init__(self, events: EventBus, *, timeout: float = 300) -> None:
        self._events = events
        self._timeout = timeout
        self._pending: dict[int, tuple[int, asyncio.Future[bool]]] = {}

    async def request(self, task_id: int, tool_name: str, arguments: dict) -> bool:
        with session_scope() as session:
            approval_id = create_approval(
                session, task_id, tool_name, json.dumps(arguments, default=str)
            ).id
        future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._pending[approval_id] = (task_id, future)
        self._events.publish(
            AgentEvent(
                task_id=task_id,
                phase="execute",
                type="approval_required",
                detail=f"Waiting for your approval: {tool_name}",
                payload={
                    "approval_id": approval_id,
                    "tool": tool_name,
                    "arguments": arguments,
                },
            )
        )
        status = "expired"
        try:
            allowed = await asyncio.wait_for(future, self._timeout)
            status = "approved" if allowed else "rejected"
            return allowed
        except TimeoutError:
            return False
        finally:
            self._pending.pop(approval_id, None)
            with session_scope() as session:
                row = session.get(Approval, approval_id)
                row.status = status
                row.decided_at = datetime.now(UTC)

    def resolve(self, task_id: int, approval_id: int, approve: bool) -> bool:
        """Deliver a decision. False when nothing is waiting for it."""
        entry = self._pending.get(approval_id)
        if entry is None or entry[0] != task_id or entry[1].done():
            return False
        entry[1].set_result(approve)
        return True
