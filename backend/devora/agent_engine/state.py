"""Mutable state carried through one agent run."""

from __future__ import annotations

from dataclasses import dataclass, field

from devora.ai_core.base import Message
from devora.schemas.common import AgentPhase
from devora.schemas.task import PlanStep


@dataclass
class AgentState:
    """Everything the loop needs to remember between phases."""

    task_id: int
    goal: str
    phase: AgentPhase = AgentPhase.UNDERSTAND
    messages: list[Message] = field(default_factory=list)
    plan: list[PlanStep] = field(default_factory=list)
    observations: list[str] = field(default_factory=list)
    verification: list[str] = field(default_factory=list)
    steps_used: int = 0
    report: str = ""
    tests_failed: bool = False
    unfinished: bool = False

    def advance(self, phase: AgentPhase) -> None:
        self.phase = phase

    def note(self, observation: str) -> None:
        self.observations.append(observation)
