"""Track the last workspace roots seen per session to detect mid-session moves."""

from __future__ import annotations

from dataclasses import dataclass
import logging

from cline_hooks.core.state import PluginStateStore

logger = logging.getLogger("hooks.state.workspace")


@dataclass
class _Workspace:
    roots: list[str] | None = None


_store: PluginStateStore[_Workspace] = PluginStateStore("workspace-state.json", _Workspace)


def record_workspace(task_id: str, workspace_roots: list[str]) -> None:
    """Record the workspace roots the agent has already been told about.

    Args:
        task_id: The session or task identifier.
        workspace_roots: The workspace root paths for this event.
    """
    if not workspace_roots:
        return
    _store.update(task_id, lambda state: setattr(state, "roots", list(workspace_roots)))


def should_note_workspace_change(task_id: str, workspace_roots: list[str]) -> bool:
    """Check whether the workspace roots differ from the last recorded ones.

    A session's first sighting records silently, since task start/resume has
    already delivered that context. The store is "last seen", not "ever seen",
    so returning to a previous directory fires again.

    Args:
        task_id: The session or task identifier.
        workspace_roots: The workspace root paths for this event.

    Returns:
        True if the roots changed from the last recorded value for this session.
    """
    if not workspace_roots:
        return False

    def note(state: _Workspace) -> bool:
        previous = state.roots
        state.roots = list(workspace_roots)
        return previous is not None and previous != state.roots

    return _store.update(task_id, note)


def reset(task_id: str) -> None:
    """Clear the recorded workspace roots for a session, and every per-agent entry under it.

    Args:
        task_id: The session or task identifier.
    """
    _store.reset(task_id)
