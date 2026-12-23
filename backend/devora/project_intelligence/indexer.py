"""Repository indexer: tree + stack + a compact summary for the model."""

from __future__ import annotations

from devora.project_intelligence.analyzer import ProjectAnalyzer
from devora.schemas.project import ProjectIndex, StackInfo
from devora.workspace_engine.workspace import Workspace


class ProjectIndexer:
    """Builds the context the agent reads before it plans."""

    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace
        self.analyzer = ProjectAnalyzer(workspace.root)

    def index(self) -> ProjectIndex:
        tree = self.workspace.tree()
        files = self.workspace.list_files()
        return ProjectIndex(
            project_id=0,
            root_path=str(self.workspace.root),
            tree=tree,
            stack=self.analyzer.analyze(files),
        )

    def summary(self, *, max_files: int = 200) -> str:
        """Plain-text project summary used in prompts."""
        files = self.workspace.list_files()
        stack = self.analyzer.analyze(files)
        languages = ", ".join(f"{k} ({v})" for k, v in stack.languages.items()) or "none"
        frameworks = ", ".join(stack.frameworks) or "none detected"
        listing = "\n".join(files[:max_files]) or "(empty workspace)"
        more = "" if len(files) <= max_files else f"\n... {len(files) - max_files} more files"
        return (
            f"Project root: {self.workspace.root}\n"
            f"Files: {stack.file_count}\n"
            f"Languages: {languages}\n"
            f"Frameworks: {frameworks}\n"
            f"Manifests: {', '.join(stack.manifests) or 'none'}\n"
            f"File listing:\n{listing}{more}"
        )

    @staticmethod
    def empty_stack() -> StackInfo:
        return StackInfo()
