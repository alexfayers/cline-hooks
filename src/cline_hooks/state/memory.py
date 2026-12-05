"""Track memory-server availability and memory-write MCP tool calls during a session."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging

from cline_hooks.core.state import PluginStateStore

logger = logging.getLogger("hooks.state.memory")


@dataclass
class _MemoryWrites:
    tools: list[str] = field(default_factory=list)


@dataclass
class _Availability:
    available: bool = False


_writes = PluginStateStore("memory-state.json", _MemoryWrites, anchored=False)
_availability = PluginStateStore("memory-available.json", _Availability, anchored=False)


_MEMORY_WRITE_TOOLS: frozenset[str] = frozenset({
    "create_entities",
    "add_observations",
    "set_entity_status",
    "create_relations",
    "delete_entity",
    "delete_observations",
    "delete_relation",
})

_MEMORY_TOOLS: frozenset[str] = _MEMORY_WRITE_TOOLS | {"read_graph", "search_nodes", "get_entity_with_relations"}


def _session_key(task_id: str) -> str:
    return task_id.split(":", 1)[0]


def record_mcp_call(task_id: str, server_name: str, tool_name: str) -> None:
    """Mark the memory server available for a session when a successful MCP call reached it.

    Args:
        task_id: The session or per-agent state key.
        server_name: The MCP server name.
        tool_name: The normalised MCP tool name.
    """
    if "memory" in server_name.lower() or tool_name in _MEMORY_TOOLS:
        _availability.claim(_session_key(task_id), "available")


def memory_available(task_id: str) -> bool:
    """Check whether a memory server has responded in a session, so memory reminders apply.

    Args:
        task_id: The session or per-agent state key.

    Returns:
        True once a memory MCP call has succeeded in the session.
    """
    return _availability.get(_session_key(task_id)).available


def memory_clause(task_id: str, clause: str) -> str:
    """Return a memory clause for a reminder, or nothing when no memory server has responded.

    Args:
        task_id: The session or per-agent state key.
        clause: The reminder text that asks for a memory write.

    Returns:
        The clause when memory is available, else an empty string.
    """
    return clause if memory_available(task_id) else ""


def is_memory_write(tool_name: str) -> bool:
    """Check whether a tool name is a memory-write operation.

    Args:
        tool_name: The normalised MCP tool name (e.g. "create_entities").

    Returns:
        True if the tool is a memory-write operation.
    """
    return tool_name in _MEMORY_WRITE_TOOLS


def record_memory_write(task_id: str, tool_name: str) -> None:
    """Record that a memory-write tool was called for a session.

    Args:
        task_id: The session or task identifier.
        tool_name: The memory-write tool that was called.
    """
    _writes.update(task_id, lambda state: setattr(state, "tools", sorted({*state.tools, tool_name})))


def has_memory_writes(task_id: str) -> bool:
    """Check whether any memory-write tools were called for a session.

    Args:
        task_id: The session or task identifier.

    Returns:
        True if at least one memory-write tool was called.
    """
    return bool(_writes.get(task_id).tools)


def reset(task_id: str) -> None:
    """Clear recorded memory writes for a session, and every per-agent entry under it.

    Args:
        task_id: The session or task identifier.
    """
    _writes.reset(task_id)
    _availability.reset(task_id)
