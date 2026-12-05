"""Track which subagents are live or finished during a session."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from cline_hooks.state.jsonfile import discard_prefix, read_json, updated_json
from cline_hooks.state.paths import get_data_dir

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger("hooks.state.finished")

_LIVE_EXPIRY_SECONDS = 30 * 60
_TOUCH_INTERVAL_SECONDS = 60


def _state_path() -> Path:
    return get_data_dir() / "finished-agents.json"


def mark_finished(state_key: str) -> None:
    """Record that a subagent has finished.

    Args:
        state_key: The subagent's per-agent state key (`<task_id>:<agent_id>`).
    """
    empty: dict[str, bool | float] = {}
    with updated_json(_state_path(), empty) as data:
        data[state_key] = True


def mark_started(state_key: str) -> None:
    """Record that a subagent is live, clearing any finished flag from an earlier run.

    Args:
        state_key: The subagent's per-agent state key (`<task_id>:<agent_id>`).
    """
    empty: dict[str, bool | float] = {}
    with updated_json(_state_path(), empty) as data:
        data[state_key] = time.time()


def touch_live(state_key: str) -> None:
    """Refresh a live subagent's last-seen time, so only one that went silent expires.

    Args:
        state_key: The subagent's per-agent state key (`<task_id>:<agent_id>`).
    """
    now = time.time()
    data: dict[str, bool | float] = read_json(_state_path(), {})
    seen = data.get(state_key)
    if isinstance(seen, bool) or not isinstance(seen, float) or now - seen < _TOUCH_INTERVAL_SECONDS:
        return
    empty: dict[str, bool | float] = {}
    with updated_json(_state_path(), empty) as data:
        data[state_key] = now


def finished_keys(task_id: str) -> set[str]:
    """Return the state keys of a session's finished subagents.

    Args:
        task_id: The session or task identifier.

    Returns:
        Every finished per-agent state key nested under the session.
    """
    data: dict[str, bool | float] = read_json(_state_path(), {})
    prefix = f"{task_id}:"
    return {key for key, seen in data.items() if key.startswith(prefix) and seen is True}


def live_keys(task_id: str) -> set[str]:
    """Return the state keys of a session's subagents that have started, not stopped and not gone silent.

    Args:
        task_id: The session or task identifier.

    Returns:
        Every live per-agent state key nested under the session.
    """
    now = time.time()
    data: dict[str, bool | float] = read_json(_state_path(), {})
    prefix = f"{task_id}:"
    return {
        key
        for key, seen in data.items()
        if key.startswith(prefix) and not isinstance(seen, bool) and now - seen < _LIVE_EXPIRY_SECONDS
    }


def reset(task_id: str) -> None:
    """Clear every finished-subagent record under a session.

    Args:
        task_id: The session or task identifier.
    """
    discard_prefix(_state_path(), f"{task_id}:")
