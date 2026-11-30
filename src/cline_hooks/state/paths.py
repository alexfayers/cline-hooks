from __future__ import annotations

from functools import cache
import logging
from pathlib import Path

from platformdirs import user_data_dir

from cline_hooks.state.path_migration import LOCK, migrate
from cline_hooks.state.tool_paths import old_tool_dir, tool_dir

logger = logging.getLogger("hooks.state.paths")

_TOOL = "cline-hooks"
_KIND = "state"
RUN = "run"
"""The folder in the state folder that may hold the live hook socket and its lock, never copied."""


def _state_dir() -> Path:
    """Return the state folder, or the folder it is copied from while the copy fails.

    The files of `old_tool_dir` are copied once, else those of the platform data directory from before the shared
    root. Where `old_tool_dir` is the state folder itself, the platform data directory is copied only while that
    folder holds nothing but the lock and `RUN`. `RUN` is never copied. The old files stay in place.
    """
    new = tool_dir(_TOOL, _KIND)
    old = old_tool_dir(_TOOL, _KIND)
    holds_state = False
    if old == new or not old.is_dir():
        holds_state = old == new and new.is_dir() and any(entry.name not in {LOCK, RUN} for entry in new.iterdir())
        old = Path(user_data_dir(_TOOL))
    children = [] if holds_state or not old.is_dir() else sorted(old.iterdir())
    copies = [(child, new / child.name) for child in children if child.name != RUN]
    try:
        failures = migrate({_KIND: new}, copies)
    except OSError as error:
        failures = {_KIND: str(error)}
    if failures:
        logger.warning("could not copy %s to %s, using the old folder: %s", old, new, failures[_KIND])
        return old
    return new


@cache
def get_data_dir() -> Path:
    """Return the data directory for cline-hooks state files: the `data_dir` setting, else under the XDG state home."""
    from cline_hooks.settings import load_settings  # ruff: ignore[import-outside-top-level]

    data_dir = load_settings().data_dir or _state_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir
