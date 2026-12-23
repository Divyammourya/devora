"""Tool registry dispatch and its error surfaces."""

from __future__ import annotations

from devora.tools.registry import build_default_registry


async def test_tools_are_registered(workspace):
    registry = build_default_registry(workspace)
    for name in (
        "list_files", "read_file", "write_file", "apply_patch",
        "run_command", "run_tests", "git_status", "git_diff", "git_commit",
    ):
        assert registry.get(name) is not None
    assert {spec.name for spec in registry.specs()} == set(registry.names())


async def test_write_then_read_via_tools(workspace):
    registry = build_default_registry(workspace)
    await registry.invoke("write_file", {"path": "a.txt", "content": "hello"})
    observation = await registry.invoke("read_file", {"path": "a.txt"})
    assert "hello" in observation


async def test_unknown_tool_and_bad_arguments_are_reported(workspace):
    registry = build_default_registry(workspace)
    assert "unknown tool" in await registry.invoke("nope", {})
    assert "bad arguments" in await registry.invoke("read_file", {"wrong": 1})


async def test_path_escape_is_reported_not_raised(workspace):
    registry = build_default_registry(workspace)
    observation = await registry.invoke("read_file", {"path": "../secret.txt"})
    assert observation.startswith("ERROR")


async def test_run_command_tool_reports_exit_code(workspace):
    workspace.write_text("ok.py", "print('fine')\n")
    registry = build_default_registry(workspace)
    observation = await registry.invoke("run_command", {"command": "python3 ok.py"})
    assert '"exit_code": 0' in observation
    assert "fine" in observation
