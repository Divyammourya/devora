"""Application configuration.

Every runtime knob is environment driven (prefix ``DEVORA_``) so that the same
image can run in development and in a locked-down deployment without edits.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings, loaded from the environment / ``.env``."""

    model_config = SettingsConfigDict(
        env_prefix="DEVORA_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Devora AI"
    environment: str = "development"

    # Persistence
    database_url: str = "sqlite:///./devora.db"

    # Sandbox boundaries for everything the agent touches.
    workspace_root: Path = Field(default=Path("./workspaces"))
    max_file_bytes: int = 512_000
    max_tree_entries: int = 2_000

    # Command execution limits.
    command_timeout_seconds: int = 60
    max_output_bytes: int = 100_000
    require_command_approval: bool = True
    approval_timeout_seconds: int = 300

    # "docker" isolates every command; "none" runs them directly on this machine.
    sandbox: Literal["docker", "none"] = "docker"
    sandbox_image: str = "devora-sandbox:latest"

    # AI provider (provider-independent: any OpenAI-compatible endpoint).
    provider: str = "openai_compatible"
    model: str = ""  # set DEVORA_MODEL to the model id your provider exposes
    api_base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    temperature: float = 0.0
    max_agent_steps: int = 12
    max_context_tokens: int = 24_000

    @property
    def workspace_path(self) -> Path:
        """Absolute, created workspace root."""
        root = self.workspace_root.expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor (one instance per process)."""
    return Settings()
