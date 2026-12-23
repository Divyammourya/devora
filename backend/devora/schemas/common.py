"""Shared primitives."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    app: str
    version: str
    environment: str


class ErrorResponse(BaseModel):
    detail: str


class FileNode(BaseModel):
    path: str
    name: str
    is_dir: bool
    size: int = 0
    children: list[FileNode] = Field(default_factory=list)


class CommandResult(BaseModel):
    command: list[str]
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False
    truncated: bool = False


class FileEdit(BaseModel):
    """One file to create or overwrite inside the workspace."""

    path: str
    content: str


class TestOutcome(BaseModel):
    framework: str
    command: list[str]
    passed: bool
    exit_code: int
    output: str
    duration_ms: int


class AgentPhase(str, Enum):
    UNDERSTAND = "understand"
    PLAN = "plan"
    EXECUTE = "execute"
    OBSERVE = "observe"
    VERIFY = "verify"
    REPORT = "report"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    INCOMPLETE = "incomplete"  # step budget hit or an action was refused
    FAILED = "failed"
