"""In-process event bus for streaming agent progress to the UI."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from devora.schemas.task import AgentEvent


class EventBus:
    """Fan-out publisher; each subscriber gets its own queue."""

    def __init__(self) -> None:
        self._subscribers: dict[int, set[asyncio.Queue[AgentEvent]]] = {}

    def subscribe(self, task_id: int) -> asyncio.Queue[AgentEvent]:
        queue: asyncio.Queue[AgentEvent] = asyncio.Queue(maxsize=500)
        self._subscribers.setdefault(task_id, set()).add(queue)
        return queue

    def unsubscribe(self, task_id: int, queue: asyncio.Queue[AgentEvent]) -> None:
        subscribers = self._subscribers.get(task_id)
        if subscribers:
            subscribers.discard(queue)
            if not subscribers:
                self._subscribers.pop(task_id, None)

    def publish(self, event: AgentEvent) -> None:
        for queue in list(self._subscribers.get(event.task_id, ())):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:  # slow consumer: drop rather than block
                pass

    async def stream(
        self, task_id: int, *, timeout: float = 300.0
    ) -> AsyncIterator[AgentEvent]:
        """Yield events for a task until a ``done`` event or the timeout."""
        queue = self.subscribe(task_id)
        try:
            while True:
                event = await asyncio.wait_for(queue.get(), timeout=timeout)
                yield event
                if event.type == "done":
                    break
        finally:
            self.unsubscribe(task_id, queue)
