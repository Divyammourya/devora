"""Tool registry: JSON-schema specs plus async handlers.

The model only ever sees ``ToolSpec`` objects; execution goes through the
handlers below, which are all built on the guarded engines.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from devora.ai_core.base import ToolSpec
from devora.coding_engine.file_ops import CodingEngine
from devora.execution_engine.runner import CommandRunner
from devora.project_intelligence import symbols
from devora.testing_engine.runner import TestingEngine
from devora.version_control_engine.git_service import GitService
from devora.workspace_engine.workspace import Workspace

logger = logging.getLogger(__name__)

Handler = Callable[..., Awaitable[str]]


@dataclass
class Tool:
    """One callable tool."""

    spec: ToolSpec
    handler: Handler
    requires_approval: bool = False


@dataclass
class ToolRegistry:
    """Name-keyed collection of tools."""

    _tools: dict[str, Tool] = field(default_factory=dict)

    def register(self, tool: Tool) -> None:
        if tool.spec.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.spec.name}")
        self._tools[tool.spec.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self) -> list[ToolSpec]:
        return [self._tools[name].spec for name in self.names()]

    async def invoke(self, name: str, arguments: dict[str, Any]) -> str:
        """Run a tool by name and return its textual observation."""
        tool = self._tools.get(name)
        if tool is None:
            return f"ERROR: unknown tool {name!r}. Available: {', '.join(self.names())}"
        try:
            return await tool.handler(**arguments)
        except TypeError as exc:
            return f"ERROR: bad arguments for {name}: {exc}"
        except Exception as exc:  # noqa: BLE001 - reported back to the model
            logger.warning("tool %s failed: %s", name, exc)
            return f"ERROR: {type(exc).__name__}: {exc}"


def _json(data: Any) -> str:
    return json.dumps(data, indent=2, default=str)[:8000]


def build_default_registry(
    workspace: Workspace,
    *,
    runner: CommandRunner | None = None,
    max_file_bytes: int = 512_000,
) -> ToolRegistry:
    """Wire the standard tool set to a workspace."""
    coding = CodingEngine(workspace)
    runner = runner or CommandRunner(workspace.root)
    testing = TestingEngine(workspace.root, runner)
    git = GitService(workspace.root, runner)
    registry = ToolRegistry()

    async def list_files(pattern: str = "*") -> str:
        files = workspace.list_files(pattern)
        return _json({"count": len(files), "files": files[:400]})

    async def read_file(path: str) -> str:
        content = workspace.read_text(path, max_bytes=max_file_bytes)
        return f"--- {path} ---\n{content}"

    async def find_symbol(name: str) -> str:
        return _json(symbols.find_symbol(workspace, name))

    async def search_code(text: str) -> str:
        return _json(symbols.search_code(workspace, text))

    async def write_file(path: str, content: str) -> str:
        written = coding.write(path, content)
        return f"Wrote {len(content)} bytes to {written}"

    async def apply_patch(path: str, old: str, new: str) -> str:
        diff = coding.patch(path, old, new)
        return f"Patched {path}\n{diff[:6000]}"

    async def run_command(command: str) -> str:
        result = await runner.run(command)
        return _json(
            {
                "command": result.command,
                "exit_code": result.exit_code,
                "timed_out": result.timed_out,
                "stdout": result.stdout[-4000:],
                "stderr": result.stderr[-4000:],
            }
        )

    async def run_tests() -> str:
        outcome = await testing.run()
        if outcome is None:
            return "No test suite detected in this project."
        return _json(outcome.model_dump())

    async def git_status() -> str:
        result = await git.status()
        return _json({"exit_code": result.exit_code, "output": result.stdout or result.stderr})

    async def git_diff() -> str:
        result = await git.diff()
        return _json({"exit_code": result.exit_code, "output": result.stdout[-6000:]})

    async def git_commit(message: str) -> str:
        staged = await git.add_all()
        if staged.exit_code != 0:
            return _json({"error": "git add failed", "stderr": staged.stderr})
        result = await git.commit(message)
        return _json({"exit_code": result.exit_code, "output": result.stdout or result.stderr})

    registry.register(
        Tool(
            ToolSpec(
                name="list_files",
                description="List files in the project, optionally filtered by a glob pattern.",
                parameters={
                    "type": "object",
                    "properties": {"pattern": {"type": "string", "default": "*"}},
                },
            ),
            list_files,
        )
    )
    registry.register(
        Tool(
            ToolSpec(
                name="read_file",
                description="Read a UTF-8 text file from the project.",
                parameters={
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            ),
            read_file,
        )
    )
    for name, argument, description, handler in (
        (
            "find_symbol",
            "name",
            "Find where a Python function, class or method is defined.",
            find_symbol,
        ),
        ("search_code", "text", "Find lines containing exact text.", search_code),
    ):
        registry.register(
            Tool(
                ToolSpec(
                    name=name,
                    description=description,
                    parameters={
                        "type": "object",
                        "properties": {argument: {"type": "string"}},
                        "required": [argument],
                    },
                ),
                handler,
            )
        )
    registry.register(
        Tool(
            ToolSpec(
                name="write_file",
                description="Create or overwrite a file with the given full content.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["path", "content"],
                },
            ),
            write_file,
        )
    )
    registry.register(
        Tool(
            ToolSpec(
                name="apply_patch",
                description=(
                    "Replace an exact snippet in an existing file. `old` must appear "
                    "exactly once."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "old": {"type": "string"},
                        "new": {"type": "string"},
                    },
                    "required": ["path", "old", "new"],
                },
            ),
            apply_patch,
        )
    )
    registry.register(
        Tool(
            ToolSpec(
                name="run_command",
                description=(
                    "Run one allowlisted command in the project root "
                    "(python3, pip, npm, pytest, git, ls, ...). No shell operators."
                ),
                parameters={
                    "type": "object",
                    "properties": {"command": {"type": "string"}},
                    "required": ["command"],
                },
            ),
            run_command,
            requires_approval=True,
        )
    )
    registry.register(
        Tool(
            ToolSpec(
                name="run_tests",
                description="Detect and run the project's test suite, returning the outcome.",
                parameters={"type": "object", "properties": {}},
            ),
            run_tests,
        )
    )
    registry.register(
        Tool(
            ToolSpec(
                name="git_status",
                description="Show the working tree status.",
                parameters={"type": "object", "properties": {}},
            ),
            git_status,
        )
    )
    registry.register(
        Tool(
            ToolSpec(
                name="git_diff",
                description="Show unstaged changes.",
                parameters={"type": "object", "properties": {}},
            ),
            git_diff,
        )
    )
    registry.register(
        Tool(
            ToolSpec(
                name="git_commit",
                description="Stage all changes and commit them with a message.",
                parameters={
                    "type": "object",
                    "properties": {"message": {"type": "string"}},
                    "required": ["message"],
                },
            ),
            git_commit,
            requires_approval=True,
        )
    )
    return registry
