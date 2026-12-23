"""Test discovery and execution."""

from __future__ import annotations

import logging
from pathlib import Path

from devora.execution_engine.runner import CommandRunner
from devora.schemas.common import TestOutcome

logger = logging.getLogger(__name__)


class TestingEngine:
    """Runs the right test command for the detected stack."""

    __test__ = False  # not a pytest test class, despite the name

    def __init__(self, root: Path, runner: CommandRunner | None = None) -> None:
        self.root = Path(root)
        self.runner = runner or CommandRunner(self.root)

    def detect(self) -> tuple[str, str] | None:
        """Return ``(framework, command)`` for this project, or ``None``."""
        root = self.root
        has_pytest_config = (root / "pytest.ini").exists() or (root / "pyproject.toml").exists()
        if has_pytest_config and ((root / "tests").is_dir() or list(root.glob("test_*.py"))):
            return "pytest", "python3 -m pytest -q"
        if list(root.glob("test_*.py")) or (root / "tests").is_dir():
            return "pytest", "python3 -m pytest -q"
        package_json = root / "package.json"
        if package_json.exists() and '"test"' in package_json.read_text(
            encoding="utf-8", errors="replace"
        ):
            return "npm", "npm test --silent"
        return None

    async def run(self, *, timeout: int | None = None) -> TestOutcome | None:
        """Run the detected suite; ``None`` when no suite is present."""
        detected = self.detect()
        if detected is None:
            logger.info("No test suite detected in %s", self.root)
            return None
        framework, command = detected
        result = await self.runner.run(command, timeout=timeout)
        output = (result.stdout + result.stderr).strip()
        return TestOutcome(
            framework=framework,
            command=result.command,
            passed=result.exit_code == 0 and not result.timed_out,
            exit_code=result.exit_code,
            output=output[:8000],
            duration_ms=result.duration_ms,
        )
