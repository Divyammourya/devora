"""Git operations, executed through the guarded command runner."""

from __future__ import annotations

import logging
from pathlib import Path

from devora.execution_engine.runner import CommandRunner
from devora.schemas.common import CommandResult

logger = logging.getLogger(__name__)


class GitService:
    """Minimal git surface the agent needs."""

    def __init__(self, root: Path, runner: CommandRunner | None = None) -> None:
        self.root = Path(root)
        self.runner = runner or CommandRunner(self.root)

    def is_repo(self) -> bool:
        return (self.root / ".git").exists()

    async def init(self) -> CommandResult:
        return await self.runner.run("git init -b main")

    async def status(self) -> CommandResult:
        return await self.runner.run("git status --porcelain=v1")

    async def diff(self) -> CommandResult:
        return await self.runner.run("git diff")

    async def add_all(self) -> CommandResult:
        return await self.runner.run("git add -A")

    async def commit(self, message: str) -> CommandResult:
        safe = message.replace('"', "'")[:200]
        return await self.runner.run(f'git commit -m "{safe}"')
