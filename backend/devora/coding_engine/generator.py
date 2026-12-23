"""Turns a plan's file list into real files on disk."""

from __future__ import annotations

from devora.schemas.common import FileEdit
from devora.workspace_engine.workspace import Workspace


class ProjectGenerator:
    """Applies validated file edits to a workspace."""

    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace

    def apply(self, edits: list[FileEdit]) -> list[str]:
        """Write every edit, returning the paths that changed."""
        written: list[str] = []
        for edit in edits:
            written.append(self.workspace.write_text(edit.path, edit.content))
        return written
