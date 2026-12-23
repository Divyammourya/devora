"""Path and command guards.

Every filesystem or process action the agent requests passes through here
first: paths must resolve inside the workspace, commands must be on the
allowlist and free of shell metacharacters.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path


class SecurityError(RuntimeError):
    """Raised when an agent action would leave the sandbox."""


class PathGuard:
    """Confines file access to a workspace root."""

    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative: str) -> Path:
        """Resolve ``relative`` against the root, refusing anything outside it."""
        if not relative or relative.strip() == "":
            raise SecurityError("Empty path.")
        candidate = Path(relative)
        if candidate.is_absolute():
            raise SecurityError(f"Absolute paths are not allowed: {relative}")
        if any(part == ".." for part in candidate.parts):
            raise SecurityError(f"Path traversal is not allowed: {relative}")
        target = (self.root / candidate).resolve()
        if target != self.root and self.root not in target.parents:
            raise SecurityError(f"Path escapes the workspace: {relative}")
        return target

    def relative(self, absolute: Path) -> str:
        """Workspace-relative POSIX path for display."""
        return absolute.resolve().relative_to(self.root).as_posix()


@dataclass(frozen=True)
class CommandPolicy:
    """Allowlist-based command screening."""

    allowed_executables: frozenset[str] = frozenset(
        {
            "python", "python3", "pip", "pip3", "pytest", "node", "npm", "npx",
            "git", "ls", "cat", "echo", "mkdir", "touch", "pwd", "ruff", "mypy",
        }
    )
    forbidden_fragments: tuple[str, ...] = (
        "rm -rf /", "sudo", "shutdown", "reboot", "mkfs", ":(){",
        "curl ", "wget ", "/etc/passwd", "chmod 777 /",
    )

    def check(self, command: str) -> list[str]:
        """Validate a command string and return its argv, or raise."""
        if not command or not command.strip():
            raise SecurityError("Empty command.")
        lowered = command.lower()
        for fragment in self.forbidden_fragments:
            if fragment in lowered:
                raise SecurityError(f"Command contains a forbidden fragment: {fragment!r}")
        for meta in ("&&", "||", ";", "|", ">", "<", "`", "$(", "\n", "\r"):
            if meta in command:
                raise SecurityError(
                    f"Shell operator {meta!r} is not allowed; run one command per call."
                )
        try:
            argv = shlex.split(command)
        except ValueError as exc:
            raise SecurityError(f"Could not parse command: {exc}") from exc
        if not argv:
            raise SecurityError("Empty command.")
        executable = Path(argv[0]).name
        if executable not in self.allowed_executables:
            raise SecurityError(
                f"Executable {executable!r} is not on the allowlist: "
                f"{sorted(self.allowed_executables)}"
            )
        return argv

    def needs_approval(self, argv: list[str]) -> bool:
        """Mutating commands need a human go-ahead when approval is enabled."""
        executable = Path(argv[0]).name
        return executable in {"pip", "pip3", "npm", "npx", "git"} and any(
            verb in argv for verb in ("install", "add", "push", "commit", "reset")
        )
