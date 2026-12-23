"""Find definitions and text in a project.

Adapted from EON's coding workspace (symbol extractor and search manager),
rebuilt on Devora's confined ``Workspace``.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from devora.security.policy import SecurityError
from devora.workspace_engine.workspace import Workspace


def _sources(workspace: Workspace, pattern: str) -> Iterator[tuple[str, str]]:
    for path in workspace.list_files(pattern):
        try:
            text = workspace.read_text(path)
        except (OSError, SecurityError):
            continue
        if "\0" not in text:  # skip binary files
            yield path, text


def find_symbol(workspace: Workspace, name: str) -> list[dict]:
    """Python functions, classes and methods called ``name`` (or ``Class.name``)."""
    matches: list[dict] = []
    definitions = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    for path, text in _sources(workspace, "*.py"):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        for node in tree.body:
            if not isinstance(node, definitions):
                continue
            found = [(node.name, node)]
            if isinstance(node, ast.ClassDef):
                found += [
                    (f"{node.name}.{child.name}", child)
                    for child in node.body
                    if isinstance(child, definitions)
                ]
            for qualified, item in found:
                if name in (qualified, item.name):
                    matches.append(
                        {
                            "name": qualified,
                            "file": path,
                            "line": item.lineno,
                            "end_line": item.end_lineno,
                        }
                    )
    return matches


def search_code(workspace: Workspace, text: str, limit: int = 50) -> list[dict]:
    """Lines containing ``text``, with file and line number."""
    matches: list[dict] = []
    if not text:
        return matches
    for path, content in _sources(workspace, "*"):
        for number, line in enumerate(content.splitlines(), start=1):
            if text in line:
                matches.append({"file": path, "line": number, "text": line.strip()[:200]})
                if len(matches) >= limit:
                    return matches
    return matches
