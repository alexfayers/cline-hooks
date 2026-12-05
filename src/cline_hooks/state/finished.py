"""Track which subagents are live or finished during a session."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import time

from cline_hooks.core.state import PluginStateStore

logger = logging.getLogger("hooks.state.finished")

_LIVE_EXPIRY_SECONDS = 30 * 60
_TOUCH_INTERVAL_SECONDS = 60


@dataclass
class _Subagent:
    finished: bool | None = None
    seen: float | None = None


_store: PluginStateStore[_Subagent] = PluginStateStore("finished-agents.json", _Subagent, anchored=False)


def mark_finished(state_key: str) -> None:
    """Record that a subagent has finished.

    Args:
        state_key: The subagent's per-agent state key (`<task_id>:<agent_id>`).
    """
    _store.update(state_key, lambda state: setattr(state, "finished", True))


def mark_started(state_key: str) -> None:
    """Record that a subagent has started, clearing any earlier finished record.

    Args:
        state_key: The subagent's per-agent state key (`<task_id>:<agent_id>`).
    """

    def start(state: _Subagent) -> None:
        state.finished = False
        state.seen = time.time()

    _store.update(state_key, start)


def touch_live(state_key: str) -> None:
    """Refresh a live subagent's last-seen time, so only one that went silent expires.

    Args:
        state_key: The subagent's per-agent state key (`<task_id>:<agent_id>`).
    """
    now = time.time()
    seen = _store.get(state_key).seen
    if seen is None or now - seen < _TOUCH_INTERVAL_SECONDS:
        return
    _store.update(state_key, lambda state: setattr(state, "seen", now))


def finished_keys(task_id: str) -> set[str]:
    """Return the state keys of a session's finished subagents.

    Args:
        task_id: The session or task identifier.

    Returns:
        Every finished per-agent state key nested under the session.
    """
    return {key for key, state in _store.nested(task_id).items() if state.finished is True}


def live_keys(task_id: str) -> set[str]:
    """Return the state keys of a session's subagents that have started, not stopped and not gone silent.

    Args:
        task_id: The session or task identifier.

    Returns:
        Every live per-agent state key nested under the session.
    """
    now = time.time()
    return {
        key
        for key, state in _store.nested(task_id).items()
        if state.finished is False and state.seen is not None and now - state.seen < _LIVE_EXPIRY_SECONDS
    }


def reset(task_id: str) -> None:
    """Clear every finished-subagent record under a session.

    Args:
        task_id: The session or task identifier.
    """
    _store.reset(task_id)
