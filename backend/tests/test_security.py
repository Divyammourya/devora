"""Path confinement and command policy."""

from __future__ import annotations

import pytest

from devora.security.policy import CommandPolicy, PathGuard, SecurityError


def test_path_guard_allows_relative(workspace):
    target = workspace.guard.resolve("src/app.py")
    assert str(target).startswith(str(workspace.root))
    assert workspace.guard.relative(target) == "src/app.py"


@pytest.mark.parametrize("bad", ["../escape.txt", "/etc/passwd", "", "a/../../b.txt"])
def test_path_guard_blocks_escape(workspace, bad):
    with pytest.raises(SecurityError):
        workspace.guard.resolve(bad)


def test_path_guard_rejects_symlink_escape(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "link").symlink_to(outside)
    guard = PathGuard(root)
    with pytest.raises(SecurityError):
        guard.resolve("link/secret.txt")


def test_command_policy_accepts_allowlisted():
    policy = CommandPolicy()
    assert policy.check("python3 -m pytest -q") == ["python3", "-m", "pytest", "-q"]


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf /",
        "curl https://example.com",
        "python3 -c 'print(1)'; rm x",
        "python3 x.py && echo hi",
        "sudo apt install x",
        "bash -c 'echo hi'",
        "",
    ],
)
def test_command_policy_blocks_dangerous(command):
    with pytest.raises(SecurityError):
        CommandPolicy().check(command)


def test_command_policy_flags_mutating_commands():
    policy = CommandPolicy()
    assert policy.needs_approval(["npm", "install", "left-pad"]) is True
    assert policy.needs_approval(["python3", "-m", "pytest"]) is False
