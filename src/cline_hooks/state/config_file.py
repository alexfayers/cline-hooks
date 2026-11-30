"""The place of the cline-hooks config file."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cline_hooks.state.tool_paths import tool_dir

if TYPE_CHECKING:
    from pathlib import Path


def config_file() -> Path:
    """Return the path of `config.toml`, in the config folder of cline-hooks."""
    return tool_dir("cline-hooks", "config") / "config.toml"
