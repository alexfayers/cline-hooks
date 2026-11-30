"""The place of the cline-hooks config file, and the environment variable of each setting."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cline_hooks.state.tool_paths import tool_dir

if TYPE_CHECKING:
    from pathlib import Path

ENV_PREFIX = "CLINE_HOOKS_"
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off"})


def env_name(setting: str) -> str:
    """Return the environment variable of ``setting``."""
    return f"{ENV_PREFIX}{setting.upper()}"


def config_file() -> Path:
    """Return the path of `config.toml`, in the config folder of cline-hooks."""
    return tool_dir("cline-hooks", "config") / "config.toml"
