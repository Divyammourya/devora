"""Workspace read/write, tree and coding-engine patching."""

from __future__ import annotations

import pytest

from devora.coding_engine.file_ops import CodingEngine


def test_write_and_read_roundtrip(workspace):
    workspace.write_text("src/main.py", "print('hello')\n")
    assert workspace.read_text("src/main.py") == "print('hello')\n"
    assert (workspace.root / "src" / "main.py").exists()


def test_tree_skips_noise(workspace):
    workspace.write_text("app.py", "x = 1\n")
    (workspace.root / "node_modules").mkdir()
    (workspace.root / "node_modules" / "junk.js").write_text("//")
    paths = [node["path"] for node in workspace.tree()]
    assert "app.py" in paths
    assert not any("node_modules" in p for p in paths)


def test_patch_replaces_unique_snippet(workspace):
    workspace.write_text("app.py", "value = 1\nprint(value)\n")
    engine = CodingEngine(workspace)
    diff = engine.patch("app.py", "value = 1", "value = 2")
    assert "+value = 2" in diff
    assert workspace.read_text("app.py").startswith("value = 2")


def test_patch_rejects_missing_and_ambiguous_targets(workspace):
    workspace.write_text("app.py", "a\na\n")
    engine = CodingEngine(workspace)
    with pytest.raises(ValueError):
        engine.patch("app.py", "zzz", "yyy")
    with pytest.raises(ValueError):
        engine.patch("app.py", "a", "b")


def test_read_missing_file(workspace):
    with pytest.raises(FileNotFoundError):
        workspace.read_text("nope.py")
