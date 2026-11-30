"""Codex hook installation - patches ~/.codex/hooks.json."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from cline_hooks.core.install import JsonHookInstaller


def home_dir() -> Path:
    """Return Codex's config directory.

    Returns:
        ~/.codex.
    """
    return Path.home() / ".codex"


class CodexInstaller(JsonHookInstaller):
    """Installs cline-hooks into Codex's hooks file.

    Codex reuses Claude Code's config shape, so the default entry format applies.
    """

    help: ClassVar[str] = "Install Codex hooks into ~/.codex/hooks.json"

    def config_path(self, target: str | None) -> Path:
        """Return Codex's hooks file.

        Returns:
            Path to ~/.codex/hooks.json.
        """
        return home_dir() / "hooks.json"
