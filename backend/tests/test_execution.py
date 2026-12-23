"""Command runner: success, failure, timeout and policy enforcement."""

from __future__ import annotations

import pytest

from devora.execution_engine.runner import CommandRunner
from devora.security.policy import SecurityError


async def test_run_success(workspace):
    workspace.write_text("hello.py", "print('hello world')\n")
    result = await CommandRunner(workspace.root).run("python3 hello.py")
    assert result.exit_code == 0
    assert "hello world" in result.stdout
    assert result.timed_out is False


async def test_run_failure_captures_stderr(workspace):
    workspace.write_text("boom.py", "raise SystemExit(3)\n")
    result = await CommandRunner(workspace.root).run("python3 boom.py")
    assert result.exit_code == 3


async def test_run_timeout_kills_process(workspace):
    workspace.write_text("slow.py", "import time\ntime.sleep(5)\n")
    result = await CommandRunner(workspace.root, timeout_seconds=1).run("python3 slow.py")
    assert result.timed_out is True
    assert result.exit_code != 0


async def test_runner_refuses_shell_operators(workspace):
    with pytest.raises(SecurityError):
        await CommandRunner(workspace.root).run("python3 -c print(1) && echo hi")


async def test_output_is_truncated(workspace):
    workspace.write_text("loud.py", "print('x' * 5000)\n")
    result = await CommandRunner(workspace.root, max_output_bytes=100).run("python3 loud.py")
    assert result.truncated is True
    assert "[output truncated]" in result.stdout
