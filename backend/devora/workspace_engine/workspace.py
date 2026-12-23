"""Workspace abstraction used by every other engine."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from devora.security.policy import PathGuard, SecurityError

IGNORED_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", "target",
}


@dataclass
class Workspace:
    """A project root with confined read/write access."""

    root: Path

    def __post_init__(self) -> None:
        self.guard = PathGuard(Path(self.root))
        self.root = self.guard.root

    # --- reading -----------------------------------------------------------
    def tree(self, max_depth: int = 4, max_entries: int = 2000) -> list[dict]:
        """Directory tree as nested dicts, skipping build and VCS noise."""
        count = 0

        def walk(directory: Path, depth: int) -> list[dict]:
            nonlocal count
            nodes: list[dict] = []
            if depth > max_depth:
                return nodes
            try:
                entries = sorted(
                    directory.iterdir(), key=lambda p: (p.is_file(), p.name.lower())
                )
            except OSError:
                return nodes
            for entry in entries:
                if count >= max_entries:
                    break
                if entry.is_symlink() or entry.name in IGNORED_DIRS or entry.name.startswith(".devora"):
                    continue
                count += 1
                if entry.is_dir():
                    nodes.append(
                        {
                            "path": self.guard.relative(entry),
                            "name": entry.name,
                            "is_dir": True,
                            "size": 0,
                            "children": walk(entry, depth + 1),
                        }
                    )
                else:
                    nodes.append(
                        {
                            "path": self.guard.relative(entry),
                            "name": entry.name,
                            "is_dir": False,
                            "size": entry.stat().st_size,
                            "children": [],
                        }
                    )
            return nodes

        return walk(self.root, 1)

    def list_files(self, pattern: str = "*") -> list[str]:
        """Workspace-relative file paths matching a glob."""
        return sorted(
            self.guard.relative(p)
            for p in self.root.rglob(pattern)
            if p.is_file()
            and not p.is_symlink()
            and not (set(p.relative_to(self.root).parts) & IGNORED_DIRS)
        )

    def read_text(self, relative: str, max_bytes: int = 512_000) -> str:
        """Read a text file inside the workspace."""
        path = self.guard.resolve(relative)
        if not path.exists():
            raise FileNotFoundError(relative)
        if path.stat().st_size > max_bytes:
            raise SecurityError(f"File too large to read: {relative}")
        return path.read_text(encoding="utf-8", errors="replace")

    # --- writing -----------------------------------------------------------
    def write_text(self, relative: str, content: str) -> str:
        """Atomically create or overwrite a file inside the workspace."""
        path = self.guard.resolve(relative)
        if ".git" in path.relative_to(self.root).parts:
            raise SecurityError(f"Writing inside .git is not allowed: {relative}")
        path.parent.mkdir(parents=True, exist_ok=True)
        # A fresh, unpredictable name: a planted symlink cannot redirect the write.
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
        handle, name = tempfile.mkstemp(dir=path.parent, suffix=".devora-tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.chmod(name, mode)
        os.replace(name, path)
        return self.guard.relative(path)

    def exists(self, relative: str) -> bool:
        try:
            return self.guard.resolve(relative).exists()
        except SecurityError:
            return False
