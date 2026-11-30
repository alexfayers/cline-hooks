"""Antigravity hook installation - patches ~/.gemini/config/hooks.json."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from cline_hooks.core.install import JsonHookInstaller

if TYPE_CHECKING:
    from cline_hooks.core.protocol import HookRegistration


def home_dir() -> Path:
    """Return Antigravity's config directory.

    Returns:
        ~/.gemini/config.
    """
    return Path.home() / ".gemini" / "config"


class AntigravityInstaller(JsonHookInstaller):
    """Installs cline-hooks into Antigravity's user hooks file.

    Antigravity's hooks.json maps a hook's name to its event configuration, so
    everything cline-hooks installs lives under its own name. A tool event's
    entries are hook groups behind a matcher; every other event's are handlers
    listed directly under the event key.
    """

    help: ClassVar[str] = "Install Antigravity hooks into ~/.gemini/config/hooks.json"
    root_key: ClassVar[str] = "cline-hooks"
    runs_in_shell: ClassVar[bool] = False

    def config_path(self, target: str | None) -> Path:
        """Return Antigravity's user hooks file.

        Returns:
            Path to ~/.gemini/config/hooks.json.
        """
        return home_dir() / "hooks.json"

    def build_entry(self, binary: Path, registration: HookRegistration) -> dict[str, Any]:
        """Build one Antigravity hook entry in the event's own structure.

        Returns:
            A hook group carrying the matcher where the event matches on tool
            name, otherwise a bare handler.
        """
        handler = {"type": "command", "command": str(binary)}
        if registration.matcher is None:
            return handler
        return {"matcher": registration.matcher, "hooks": [handler]}

    def entry_handlers(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        """Return the handlers of an entry of either structure.

        Returns:
            The handlers in the entry's hook group, or the entry itself.
        """
        if "hooks" in entry:
            return super().entry_handlers(entry)
        return [entry]
