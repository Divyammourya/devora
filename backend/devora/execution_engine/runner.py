"""Runs commands inside a workspace with a timeout and output caps.

No shell is involved: ``create_subprocess_exec`` takes an argv list, so shell
metacharacters cannot do anything even if the policy is bypassed.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
import uuid
from pathlib import Path

from devora.schemas.common import CommandResult
from devora.security.policy import CommandPolicy

logger = logging.getLogger(__name__)

_SECRET_NAME = re.compile(r"^DEVORA_|KEY|TOKEN|SECRET|PASSWORD", re.IGNORECASE)


def _clean_env() -> dict[str, str]:
    """The backend's environment without anything that looks like a credential."""
    return {k: v for k, v in os.environ.items() if not _SECRET_NAME.search(k)}


class CommandRunner:
    """Executes allowlisted commands inside a workspace root."""

    def __init__(
        self,
        root: Path,
        *,
        timeout_seconds: int = 60,
        max_output_bytes: int = 100_000,
        policy: CommandPolicy | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.timeout_seconds = timeout_seconds
        self.max_output_bytes = max_output_bytes
        self.policy = policy or CommandPolicy()

    async def run(self, command: str, *, timeout: int | None = None) -> CommandResult:
        """Validate and run one command, capturing bounded output."""
        argv = self.policy.check(command)
        limit = timeout or self.timeout_seconds
        started = time.monotonic()
        logger.info("exec: %s (cwd=%s, timeout=%ss)", argv, self.root, limit)

        name = f"devora-{uuid.uuid4().hex[:12]}"
        launch = self._wrap(argv, name)
        try:
            process = await asyncio.create_subprocess_exec(
                *launch,
                env=_clean_env(),
                cwd=str(self.root),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError:
            return CommandResult(
                command=argv,
                exit_code=127,
                stdout="",
                stderr=self._missing(argv),
                duration_ms=int((time.monotonic() - started) * 1000),
            )

        timed_out = False
        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                process.communicate(), timeout=limit
            )
        except TimeoutError:
            timed_out = True
            await self._stop(name)
            process.kill()
            stdout_b, stderr_b = await process.communicate()

        stdout, cut_out = self._decode(stdout_b)
        stderr, cut_err = self._decode(stderr_b)
        return CommandResult(
            command=argv,
            exit_code=process.returncode if process.returncode is not None else -1,
            stdout=stdout,
            stderr=stderr,
            duration_ms=int((time.monotonic() - started) * 1000),
            timed_out=timed_out,
            truncated=cut_out or cut_err,
        )

    def _wrap(self, argv: list[str], name: str) -> list[str]:
        """Turn a screened command into the process actually started."""
        return argv

    def _missing(self, argv: list[str]) -> str:
        return f"Executable not found: {argv[0]}"

    async def _stop(self, name: str) -> None:
        """Extra cleanup on timeout."""

    def _decode(self, data: bytes) -> tuple[str, bool]:
        truncated = len(data) > self.max_output_bytes
        text = data[: self.max_output_bytes].decode("utf-8", errors="replace")
        if truncated:
            text += "\n[output truncated]"
        return text, truncated
