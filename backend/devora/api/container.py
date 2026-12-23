"""Service container: one place that wires settings, provider and engines."""

from __future__ import annotations

import logging
from pathlib import Path

from devora.agent_engine.approvals import ApprovalGate, AutoApproveGate, InteractiveGate
from devora.agent_engine.events import EventBus
from devora.agent_engine.orchestrator import AgentOrchestrator
from devora.ai_core.base import LLMProvider, ProviderError
from devora.ai_core.context import ContextManager
from devora.ai_core.registry import build_provider
from devora.config import Settings, get_settings
from devora.execution_engine.docker_runner import DockerRunner
from devora.execution_engine.runner import CommandRunner
from devora.project_intelligence.indexer import ProjectIndexer
from devora.testing_engine.runner import TestingEngine
from devora.tools.registry import build_default_registry
from devora.workspace_engine.workspace import Workspace

logger = logging.getLogger(__name__)


class Container:
    """Builds per-project services on demand."""

    def __init__(
        self,
        settings: Settings | None = None,
        provider: LLMProvider | None = None,
        events: EventBus | None = None,
        approvals: ApprovalGate | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._provider = provider
        self.events = events or EventBus()
        if approvals is None:
            approvals = (
                InteractiveGate(self.events, timeout=self.settings.approval_timeout_seconds)
                if self.settings.require_command_approval
                else AutoApproveGate()
            )
        self.approvals = approvals

    @property
    def provider(self) -> LLMProvider:
        """Lazily built provider; raises ProviderError when unconfigured."""
        if self._provider is None:
            self._provider = build_provider(self.settings)
        return self._provider

    def workspace(self, root_path: str | Path) -> Workspace:
        return Workspace(Path(root_path))

    def runner(self, root_path: str | Path) -> CommandRunner:
        limits = {
            "timeout_seconds": self.settings.command_timeout_seconds,
            "max_output_bytes": self.settings.max_output_bytes,
        }
        if self.settings.sandbox == "docker":
            return DockerRunner(Path(root_path), image=self.settings.sandbox_image, **limits)
        return CommandRunner(Path(root_path), **limits)

    def orchestrator(self, root_path: str | Path) -> AgentOrchestrator:
        workspace = self.workspace(root_path)
        runner = self.runner(root_path)
        return AgentOrchestrator(
            provider=self.provider,
            tools=build_default_registry(
                workspace, runner=runner, max_file_bytes=self.settings.max_file_bytes
            ),
            indexer=ProjectIndexer(workspace),
            testing=TestingEngine(workspace.root, runner),
            events=self.events,
            context=ContextManager(max_tokens=self.settings.max_context_tokens),
            approvals=self.approvals,
            max_steps=self.settings.max_agent_steps,
            temperature=self.settings.temperature,
        )

    def check_provider(self) -> str | None:
        """Return an error string when no usable provider is configured."""
        try:
            provider = self.provider
        except ProviderError as exc:
            return str(exc)
        return None if provider is not None else "No model provider configured."
