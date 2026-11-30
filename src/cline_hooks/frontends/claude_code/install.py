"""Claude Code hook installation - patches ~/.claude/settings.json."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from cline_hooks.core.install import JsonHookInstaller


def home_dir() -> Path:
    """Return Claude Code's config directory.

    Returns:
        ~/.claude.
    """
    return Path.home() / ".claude"


class ClaudeCodeInstaller(JsonHookInstaller):
    """Installs cline-hooks into Claude Code's user settings."""

    help: ClassVar[str] = "Install Claude Code hooks into ~/.claude/settings.json"

    def config_path(self, target: str | None) -> Path:
        """Return Claude Code's user settings file.

        Returns:
            Path to ~/.claude/settings.json.
        """
        return home_dir() / "settings.json"
