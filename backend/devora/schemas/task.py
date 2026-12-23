"""Task and agent-run models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from devora.schemas.common import TaskStatus


class TaskCreate(BaseModel):
    project_id: int
    goal: str = Field(min_length=1)


class PlanStep(BaseModel):
    id: int
    title: str
    detail: str = ""
    status: str = "pending"


class TaskRead(BaseModel):
    id: int
    project_id: int
    goal: str
    status: TaskStatus
    plan: list[PlanStep] = Field(default_factory=list)
    report: str | None = None
    created_at: datetime
    updated_at: datetime


class ToolCallRead(BaseModel):
    id: int
    tool_name: str
    arguments: str
    status: str
    summary: str
    duration_ms: int

    model_config = {"from_attributes": True}


class MessageRead(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskDetail(TaskRead):
    messages: list[MessageRead] = Field(default_factory=list)
    tool_calls: list[ToolCallRead] = Field(default_factory=list)


class AgentEvent(BaseModel):
    """One streamed update for the UI."""

    task_id: int
    phase: str
    type: str  # phase | thought | tool_call | tool_result | message | error | done
    detail: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)


class RunResult(BaseModel):
    task_id: int
    status: TaskStatus
    plan: list[PlanStep] = Field(default_factory=list)
    report: str
    steps_used: int = 0
    events: list[AgentEvent] = Field(default_factory=list)
