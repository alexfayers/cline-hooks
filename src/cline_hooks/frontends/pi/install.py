"""Pi hook installation - writes a bridge extension into pi's extensions directory."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from cline_hooks.core.install import Installer, remove_bridge, write_bridge

if TYPE_CHECKING:
    from cline_hooks.core.protocol import Protocol


def agent_dir() -> Path:
    """Return pi's config directory.

    Returns:
        `$PI_CODING_AGENT_DIR` where set, else ~/.pi/agent.
    """
    override = os.environ.get("PI_CODING_AGENT_DIR")
    return Path(override).expanduser() if override else Path.home() / ".pi" / "agent"


class PiInstaller(Installer):
    """Installs cline-hooks as a pi extension.

    Pi runs no hook commands, only TypeScript extensions, so the installer
    writes one that pipes each registered event to the cline-hook binary.
    """

    help: ClassVar[str] = "Install Pi hooks into extensions/cline-hooks.ts in $PI_CODING_AGENT_DIR or ~/.pi/agent"

    def extension_path(self) -> Path:
        """Return where the bridge extension is written.

        Returns:
            Path to cline-hooks.ts in pi's global extensions directory.
        """
        return agent_dir() / "extensions" / "cline-hooks.ts"

    def install(self, protocol_cls: type[Protocol], target: str | None, *, force: bool = False) -> None:
        """Write the bridge extension, pointed at the resolved binary.

        Args:
            protocol_cls: The pi protocol; the extension relays its hooks.
            target: Unused; pi's install takes no argument.
            force: Unused; the extension is always repointed at the resolved binary.
        """
        write_bridge(__package__, "extension.ts", self.extension_path())

    def uninstall(self, protocol_cls: type[Protocol], target: str | None) -> None:
        """Delete the bridge extension.

        Args:
            protocol_cls: Unused; the extension is one file.
            target: Unused; pi's install takes no argument.
        """
        remove_bridge(self.extension_path())
