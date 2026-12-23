"""File operations offered to the agent."""

from __future__ import annotations

import difflib

from devora.workspace_engine.workspace import Workspace


class CodingEngine:
    """Constrained file editing on top of a :class:`Workspace`."""

    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace

    def read(self, path: str) -> str:
        return self.workspace.read_text(path)

    def write(self, path: str, content: str) -> str:
        return self.workspace.write_text(path, content)

    def patch(self, path: str, old: str, new: str, *, count: int = 1) -> str:
        """Replace exact text in a file and return a unified diff."""
        original = self.workspace.read_text(path)
        occurrences = original.count(old)
        if occurrences == 0:
            raise ValueError(f"Patch target not found in {path}.")
        if count == 1 and occurrences > 1:
            raise ValueError(
                f"Patch target appears {occurrences} times in {path}; make it unique."
            )
        updated = original.replace(old, new, count if count > 0 else -1)
        self.workspace.write_text(path, updated)
        diff = difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
        return "".join(diff)
