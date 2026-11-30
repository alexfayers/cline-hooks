from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import time
from typing import TYPE_CHECKING, Any, cast

from cline_hooks.state.jsonfile import discard_key, discard_prefix, read_json, updated_json
from cline_hooks.state.paths import get_data_dir

if TYPE_CHECKING:
    from pathlib import Path


def _state_path() -> Path:
    return get_data_dir() / "hook-state.json"


def _counts_path() -> Path:
    return get_data_dir() / "session-counts.json"


_COUNTS_TTL_SECONDS = 30 * 24 * 60 * 60
COUNT_KINDS = ("agents", "skills", "commands", "blocks", "plugins")

_pending: dict[str, dict[str, Counter[str]]] = {}


def count(state_key: str, kind: str, name: str) -> None:
    """Add one to a session's count of a name, held in memory until `flush_counts` writes it.

    Args:
        state_key: The session's state key.
        kind: One of `COUNT_KINDS`.
        name: The counted name.
    """
    if state_key and name:
        _pending.setdefault(state_key, {}).setdefault(kind, Counter())[name] += 1


def flush_counts() -> None:
    """Add the counts held in memory to the session totals in one write, and drop sessions not counted for 30 days.

    Writes nothing when no count is held.
    """
    if not _pending:
        return
    now = time.time()
    with updated_json(_counts_path(), cast("dict[str, Any]", {})) as sessions:
        for key in [key for key, entry in sessions.items() if not _is_live(entry, now)]:
            del sessions[key]
        for key, kinds in _pending.items():
            entry = sessions.setdefault(key, {})
            entry["updated"] = now
            for kind, names in kinds.items():
                entry[kind] = dict(Counter(entry.get(kind, {})) + names)
    _pending.clear()


def _is_live(entry: object, now: float) -> bool:
    """Check whether a stored session entry is a map counted within the last 30 days.

    Returns:
        True to keep the entry.
    """
    return isinstance(entry, dict) and now - entry.get("updated", 0) < _COUNTS_TTL_SECONDS


def session_counts(state_key: str) -> dict[str, dict[str, int]]:
    """Return a session's written counts, including those of its subagents.

    Args:
        state_key: The session's state key.

    Returns:
        A count map per kind in `COUNT_KINDS`, each mapping a name to its count.
    """
    totals: dict[str, Counter[str]] = {kind: Counter() for kind in COUNT_KINDS}
    for key, entry in read_json(_counts_path(), cast("dict[str, Any]", {})).items():
        if isinstance(entry, dict) and (key == state_key or key.startswith(f"{state_key}:")):
            for kind, names in totals.items():
                names.update(entry.get(kind, {}))
    return {kind: dict(names) for kind, names in totals.items()}


@dataclass
class TaskBlockEvent:
    """A single block event recorded for a task."""

    tool_name: str
    reason: str
    timestamp: str


class TaskStateStore:
    """Persists per-task block events in a JSON file for cross-hook recall."""

    def __init__(self, path: Path | None = None) -> None:
        self._explicit_path = path

    @property
    def _path(self) -> Path:
        return self._explicit_path if self._explicit_path is not None else _state_path()

    def record_block(self, task_id: str, tool_name: str, reason: str) -> None:
        """Store that a tool was blocked for a given task.

        Args:
            task_id: The session or task identifier.
            tool_name: The tool that was blocked.
            reason: The reason for blocking.
        """
        event = TaskBlockEvent(
            tool_name=tool_name,
            reason=reason,
            timestamp=datetime.now(tz=UTC).isoformat(),
        )
        with updated_json(self._path, cast("dict[str, list[dict[str, str]]]", {})) as data:
            data.setdefault(task_id, []).append(asdict(event))

    def get_blocks(self, task_id: str) -> list[TaskBlockEvent]:
        """Retrieve all block events for a task.

        Args:
            task_id: The session or task identifier.

        Returns:
            List of block events, oldest first.
        """
        data: dict[str, list[dict[str, str]]] = read_json(self._path, {})
        return [TaskBlockEvent(**e) for e in data.get(task_id, [])]

    def clear_blocks(self, task_id: str, *, discard_children: bool = True) -> None:
        """Clear block history for a task.

        Args:
            task_id: The session or task identifier.
            discard_children: Also clear every per-agent history nested under
                this task id. Set False for a per-turn reset that must not
                disturb another agent's still-running block history.
        """
        discard_key(self._path, task_id)
        if discard_children:
            discard_prefix(self._path, f"{task_id}:")
