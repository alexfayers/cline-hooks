"""Kiro hook installation - patches an agent config JSON."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from cline_hooks.core.install import InstallArgument, JsonHookInstaller

if TYPE_CHECKING:
    from cline_hooks.core.protocol import HookRegistration


def home_dir() -> Path:
    """Return Kiro's config directory.

    Returns:
        ~/.kiro.
    """
    return Path.home() / ".kiro"


class KiroInstaller(JsonHookInstaller):
    """Installs cline-hooks into a named Kiro agent config.

    Entries are flat - one command each, matcher alongside - and the agent
    config must already exist, since cline-hooks cannot author one.
    """

    help: ClassVar[str] = "Install Kiro hooks into agent config"
    argument: ClassVar[InstallArgument | None] = InstallArgument(
        name="agent_config", help="Path to Kiro agent config JSON file"
    )
    must_exist: ClassVar[bool] = True

    def config_path(self, target: str | None) -> Path:
        """Return the agent config named on the command line.

        Returns:
            Path to the agent JSON file to patch.
        """
        return Path(target or "")

    def build_entry(self, binary: Path, registration: HookRegistration) -> dict[str, Any]:
        """Build one flat Kiro hook entry.

        Returns:
            A command entry, described so it is recognisable in the agent config.
        """
        entry: dict[str, Any] = {
            "command": str(binary),
            "description": f"cline-hooks {registration.native_name}",
        }
        if registration.matcher is not None:
            entry["matcher"] = registration.matcher
        return entry

    def entry_handlers(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        """Return the handler of a flat Kiro entry.

        Returns:
            The entry itself, which holds the command.
        """
        return [entry]
