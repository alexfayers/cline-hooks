from __future__ import annotations

from functools import cache
from typing import TYPE_CHECKING

from cline_hooks.state.tool_paths import tool_dir

if TYPE_CHECKING:
    from pathlib import Path

RUN = "run"
"""The folder in the state folder that may hold the live hook socket and its lock."""


@cache
def get_data_dir() -> Path:
    """Return the private data directory for cline-hooks state files: the `data_dir` setting, else the state folder."""
    from cline_hooks.settings import load_settings  # ruff: ignore[import-outside-top-level]

    data_dir = load_settings().data_dir or tool_dir("cline-hooks", "state")
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    return data_dir
