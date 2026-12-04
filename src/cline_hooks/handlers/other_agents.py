from __future__ import annotations

import json
import subprocess
from typing import Any

from cline_hooks.core.protocol import get_protocol

MAX_OTHER_AGENTS = 10
_LIST_TIMEOUT_SECONDS = 5


def _listed_agents() -> list[Any]:
    """Return the running agents the active frontend's listing command prints, or none if it cannot run."""
    command = get_protocol().agents_command
    if not command:
        return []
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=_LIST_TIMEOUT_SECONDS, check=True)
        listed = json.loads(completed.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    return listed if isinstance(listed, list) else []


def _agent_line(agent: dict[str, Any]) -> str:
    """Return one agent as a line: kind, state, working directory, then its name."""
    fields = " ".join(str(agent[key]) for key in ("kind", "state", "cwd") if agent.get(key))
    return f"{fields} - {agent['name']}" if agent.get("name") else fields


def get_other_agents(own_session: str) -> str | None:
    """Return the other running agents section, capped with a count of the rest.

    Args:
        own_session: The session id to leave out of the list.

    Returns:
        The section text, or None when no other agent is listed.
    """
    lines = [
        line
        for agent in _listed_agents()
        if isinstance(agent, dict) and agent.get("sessionId") != own_session
        if (line := _agent_line(agent))
    ]
    if not lines:
        return None
    if len(lines) > MAX_OTHER_AGENTS:
        lines = [*lines[:MAX_OTHER_AGENTS], f"+{len(lines) - MAX_OTHER_AGENTS} more"]
    return "\n".join(["Other agents:", *(f"  {line}" for line in lines)])
