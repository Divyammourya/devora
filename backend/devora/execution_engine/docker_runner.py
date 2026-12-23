"""Runs each command in a throwaway container.

The container sees the project directory and nothing else: no host files, no
backend environment, no network. If Docker is unavailable the command fails;
there is deliberately no fallback to running it on the host.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from devora.execution_engine.runner import CommandRunner
from devora.schemas.common import CommandResult

_HINT = (
    "Sandbox unavailable. Start Docker and build the image: "
    "docker build -t devora-sandbox sandbox/"
)


class DockerRunner(CommandRunner):
    def __init__(self, root: Path, *, image: str = "devora-sandbox:latest", **kwargs) -> None:
        super().__init__(root, **kwargs)
        self.image = image

    async def run(self, command: str, *, timeout: int | None = None) -> CommandResult:
        result = await super().run(command, timeout=timeout)
        if result.exit_code == 125:  # docker itself failed, not the command
            result.stderr += "\n" + _HINT
        return result

    def _wrap(self, argv: list[str], name: str) -> list[str]:
        docker = [
            "docker", "run", "--rm", "--name", name, "--pull", "never", "--init",
            "--network", "none",
            "--read-only", "--tmpfs", "/tmp",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "1g", "--cpus", "2", "--pids-limit", "256",
            "--mount", f"type=bind,source={self.root},target=/workspace",
            "--workdir", "/workspace",
        ]
        # Git hooks and config can run programs on the host, so keep them read-only.
        for entry in (".git/hooks", ".git/config"):
            if (self.root / entry).exists():
                docker += [
                    "--mount",
                    f"type=bind,source={self.root / entry},target=/workspace/{entry},readonly",
                ]
        if hasattr(os, "getuid"):  # keep file ownership sane on Linux/macOS
            docker += ["--user", f"{os.getuid()}:{os.getgid()}"]
        for pair in (
            "HOME=/tmp",
            "GIT_AUTHOR_NAME=Devora", "GIT_AUTHOR_EMAIL=agent@devora.local",
            "GIT_COMMITTER_NAME=Devora", "GIT_COMMITTER_EMAIL=agent@devora.local",
            "GIT_CONFIG_COUNT=1", "GIT_CONFIG_KEY_0=safe.directory",
            "GIT_CONFIG_VALUE_0=/workspace",
        ):
            docker += ["--env", pair]
        return [*docker, self.image, *argv]

    def _missing(self, argv: list[str]) -> str:
        return _HINT

    async def _stop(self, name: str) -> None:
        killer = await asyncio.create_subprocess_exec(
            "docker", "kill", name,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await killer.wait()
