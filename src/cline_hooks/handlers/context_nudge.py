"""Shared helpers for handoff-style nudges: the agent-team clause, and is_pi() for pi's compact wording."""

from __future__ import annotations

from cline_hooks.core.protocol import get_protocol
from cline_hooks.state.agents import has_agent_use

_TEAM_ACTIVE_CLAUSE = (
    "An agent team appears to be active this session. Before handing off, MUST collect each teammate's progress "
    "into memory/TODOs and stop the team so it does not keep running after this session ends."
)
_PI_TEAM_ACTIVE_CLAUSE = (
    "An agent team appears to be active this session. Before compacting, MUST collect each teammate's progress "
    "into the summary."
)


def is_pi() -> bool:
    """Return whether the active frontend is pi, which compacts in place of handing off."""
    spec = get_protocol().frontend_spec
    return spec is not None and spec.name == "pi"


def with_team_clause(note: str, task_id: str) -> str:
    """Append the agent-team-stop clause to a nudge when a team is active.

    Args:
        note: The base nudge text.
        task_id: The session or task identifier.

    Returns:
        The note, with the team clause appended when an agent team is active.
    """
    if has_agent_use(task_id):
        clause = _PI_TEAM_ACTIVE_CLAUSE if is_pi() else _TEAM_ACTIVE_CLAUSE
        return f"{note}\n\n{clause}"
    return note
