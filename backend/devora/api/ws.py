"""WebSocket stream of agent events."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from devora.security.origins import origin_allowed

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/tasks/{task_id}")
async def task_stream(websocket: WebSocket, task_id: int) -> None:
    """Push every agent event for one task to the client."""
    if not origin_allowed(websocket.headers.get("origin")):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    bus = websocket.app.state.container.events
    queue = bus.subscribe(task_id)
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=120.0)
            except TimeoutError:
                await websocket.send_json({"type": "ping", "task_id": task_id})
                continue
            await websocket.send_json(event.model_dump())
            if event.type == "done":
                break
    except WebSocketDisconnect:
        logger.info("client disconnected from task %s", task_id)
    finally:
        bus.unsubscribe(task_id, queue)
        try:
            await websocket.close()
        except RuntimeError:
            pass
