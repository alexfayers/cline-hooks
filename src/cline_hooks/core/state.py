"""Generic per-task JSON state store any plugin can instantiate as a singleton."""

from __future__ import annotations

import contextlib
import copy
import dataclasses
import hashlib
import logging
import time
from typing import TYPE_CHECKING, Any, cast

from cline_hooks.state.jsonfile import read_json, updated_json
from cline_hooks.state.paths import get_data_dir

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from pathlib import Path

    from _typeshed import DataclassInstance

logger = logging.getLogger("hooks.state")


def _from_unversioned(raw: dict[str, Any]) -> dict[str, Any]:
    return {"version": 1, "entries": dict(raw), "touched": {}}


_MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {0: _from_unversioned}


def _envelope(raw: dict[str, Any]) -> dict[str, Any]:
    """Return the current-version state envelope for a stored file, migrating an older shape.

    Returns:
        The envelope, or an empty one where the version is newer than this code knows or the shape is malformed.
    """
    version = raw.get("version", 0)
    while version in _MIGRATIONS:
        raw = _MIGRATIONS[version](raw)
        version = raw["version"]
    valid = version == _STATE_VERSION and isinstance(raw.get("entries"), dict) and isinstance(raw.get("touched"), dict)
    return raw if valid else {"version": _STATE_VERSION, "entries": {}, "touched": {}}


def _anchors_dir() -> Path:
    return get_data_dir() / "context-anchors"


ANCHOR_TTL_SECONDS = 7 * 24 * 60 * 60
STATE_TTL_SECONDS = 30 * 24 * 60 * 60
_STATE_VERSION = 1
_LAYERS = "_layers"
_COUNTER = "counter"


@dataclasses.dataclass(frozen=True)
class _HookContext:
    """The agent context the current hook call runs in."""

    state_key: str = ""
    anchor_id: str | None = None
    live_anchors: frozenset[str] | None = None


_context = _HookContext()


def _prune_stale_anchors() -> None:
    """Delete the anchor and lock files last written over ANCHOR_TTL_SECONDS ago."""
    cutoff = time.time() - ANCHOR_TTL_SECONDS
    for path in _anchors_dir().iterdir():
        with contextlib.suppress(OSError):
            if path.stat().st_mtime < cutoff:
                path.unlink()


def set_hook_context(state_key: str, anchor_id: str | None, context_anchors: list[str] | None) -> None:
    """Set the agent context that state reads and writes for `state_key` apply to.

    Args:
        state_key: The per-agent state key of the current call.
        anchor_id: The id of the point in the agent's context where this call fires.
        context_anchors: The ids still in the agent's context, or None to reuse the
            last list sent for `state_key` where it holds `anchor_id`.
    """
    global _context  # ruff: ignore[global-statement]
    path = _anchors_dir() / f"{hashlib.sha256(state_key.encode()).hexdigest()[:16]}.json"
    if context_anchors is None:
        cached: list[str] = read_json(path, [])
        context_anchors = cached if isinstance(cached, list) and anchor_id in cached else None
    else:
        with updated_json(path, cast("list[str]", [])) as data:
            data[:] = context_anchors
        _prune_stale_anchors()
    live = frozenset(context_anchors) if context_anchors is not None else None
    _context = _HookContext(state_key, anchor_id, live)


def _live_anchors(key: str) -> frozenset[str] | None:
    """Return the anchors still in context for `key`, or None when the current call has none for it."""
    return _context.live_anchors if key == _context.state_key else None


def _live_layers(key: str, entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Return an entry's state layers still in the current context, oldest first.

    Args:
        key: The entry's state key.
        entry: The raw entry: a plain state dict, or `_layers` of anchored changes.

    Returns:
        Every layer when the call has no anchors for `key`, else the layers with
        no anchor or an anchor still in context.
    """
    layers = entry.get(_LAYERS) if isinstance(entry, dict) else None
    if not isinstance(layers, list):
        layers = [{"anchor": None, "set": entry}] if isinstance(entry, dict) and entry else []
    live = _live_anchors(key)
    if live is None:
        return layers
    return [layer for layer in layers if layer.get("anchor") is None or layer.get("anchor") in live]


def counter() -> int:
    """Declare a dataclass state field as a counter, whose writes are stored as steps.

    Returns:
        A field defaulting to 0.
    """
    return dataclasses.field(default=0, metadata={_COUNTER: True})


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _applied(layers: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the raw state the layers' changes build, applied oldest first."""
    state: dict[str, Any] = {}
    for layer in layers:
        state.update(layer.get("set", {}))
        for name, step in layer.get("add", {}).items():
            state[name] = (state[name] if _is_count(state.get(name)) else 0) + step
        for name, tail in layer.get("extend", {}).items():
            state[name] = [*(state[name] if isinstance(state.get(name), list) else []), *tail]
    return copy.deepcopy(state)


def _change(old: dict[str, Any], new: dict[str, Any], counters: frozenset[str]) -> dict[str, Any]:
    """Return the change from `old` to `new`: counters as steps, lists as appended items, the rest as values."""
    change: dict[str, dict[str, Any]] = {}
    for name, value in new.items():
        before = old.get(name)
        if name in old and before == value:
            continue
        if name in counters and _is_count(value) and _is_count(before):
            change.setdefault("add", {})[name] = value - before
        elif isinstance(value, list) and isinstance(before, list) and value[: len(before)] == before:
            change.setdefault("extend", {})[name] = value[len(before) :]
        else:
            change.setdefault("set", {})[name] = value
    return change


def _visible(key: str, entry: dict[str, Any]) -> dict[str, Any]:
    """Return the raw state of an entry as the current context sees it.

    Returns:
        The state the live layers build, or empty when none is live.
    """
    return _applied(_live_layers(key, entry))


def _written(key: str, entry: dict[str, Any], state: dict[str, Any], counters: frozenset[str]) -> dict[str, Any]:
    """Return the raw entry to store after the current call changed its state.

    Returns:
        The plain state for a plain entry the call has no anchors for, else the
        live layers plus the change anchored to the current call, or for
        another agent's key, to that key's newest anchor.
    """
    layered = isinstance(entry, dict) and isinstance(entry.get(_LAYERS), list)
    if not layered and _live_anchors(key) is None:
        return state
    layers = _live_layers(key, entry)
    if _applied(layers) == state:
        return {_LAYERS: layers}
    newest = layers[-1].get("anchor") if layers else None
    anchor = _context.anchor_id if key == _context.state_key else newest
    if layers and newest == anchor:
        layers.pop()
    change = _change(_applied(layers), state, counters)
    return {_LAYERS: [*layers, {"anchor": anchor, **change}] if change else layers}


class PluginStateStore[StateT: "DataclassInstance"]:
    """Reads/writes one plugin's per-task-keyed JSON state file."""

    def __init__(
        self, filename: str, state_type: type[StateT], path: Path | None = None, *, anchored: bool = True
    ) -> None:
        """Configure the store's backing file and per-task dataclass shape.

        Args:
            filename: The state file's name in the cline-hooks data directory.
            state_type: The dataclass type used for each task's state entry.
            path: An explicit backing file path, overriding the data-dir default.
            anchored: Whether state written in a context that was later rewound is dropped.
                Pass False for a record that must outlive the context.
        """
        self._anchored = anchored
        self._filename = filename
        self._explicit_path = path
        self._state_type = state_type
        self._counters = frozenset(
            field.name for field in dataclasses.fields(state_type) if field.metadata.get(_COUNTER)
        )

    @property
    def _path(self) -> Path:
        return self._explicit_path if self._explicit_path is not None else get_data_dir() / self._filename

    def _visible(self, key: str, entry: dict[str, Any]) -> dict[str, Any]:
        return _visible(key, entry) if self._anchored else (entry if isinstance(entry, dict) else {})

    def _written(self, key: str, entry: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
        return _written(key, entry, state, self._counters) if self._anchored else state

    def _raw_entries(self) -> dict[str, dict[str, Any]]:
        return cast("dict[str, dict[str, Any]]", _envelope(read_json(self._path, {}))["entries"])

    @contextlib.contextmanager
    def _locked(self) -> Generator[dict[str, dict[str, Any]], None, None]:
        """Yield the raw entries under an exclusive lock, stamping the changed ones and pruning the stale."""
        with updated_json(self._path, cast("dict[str, Any]", {})) as raw:
            envelope = _envelope(raw)
            entries, touched = envelope["entries"], envelope["touched"]
            before = copy.deepcopy(entries)
            yield entries  # ruff: ignore[fallible-context-manager]
            now = time.time()
            for key, entry in entries.items():
                if key not in touched or before.get(key) != entry:
                    touched[key] = now
            for key in [key for key in entries if touched[key] < now - STATE_TTL_SECONDS]:
                del entries[key]
            envelope["touched"] = {key: touched[key] for key in entries}
            if envelope is not raw:
                raw.clear()
                raw.update(envelope)

    def _read_all(self) -> dict[str, dict[str, Any]]:
        """Read the whole state file, returning empty on a missing or corrupt file.

        Returns:
            Mapping of task IDs to their raw state field dicts, as the current context sees them.
        """
        return {key: self._visible(key, entry) for key, entry in self._raw_entries().items()}

    def _parse(self, entry: dict[str, Any]) -> StateT:
        """Build a state instance from a raw entry, falling back to defaults.

        Args:
            entry: The task's raw state field dict.

        Returns:
            The parsed state, or a default-constructed instance on a malformed entry.
        """
        try:
            return self._state_type(**entry) if isinstance(entry, dict) else self._state_type()
        except TypeError:
            return self._state_type()

    def get(self, task_id: str) -> StateT:
        """Return the state entry for a task, or a default instance if none exists.

        Args:
            task_id: The session or task identifier.

        Returns:
            The task's state, or a default-constructed instance on a missing or
            malformed entry.
        """
        return self._parse(self._read_all().get(task_id, {}))

    def nested(self, task_id: str) -> dict[str, StateT]:
        """Return the per-agent state entries nested under a task, keyed by their state key.

        Args:
            task_id: The session or task identifier.

        Returns:
            Each `<task_id>:<agent_id>` entry in file order.
        """
        prefix = f"{task_id}:"
        return {key: self._parse(entry) for key, entry in self._read_all().items() if key.startswith(prefix)}

    def update[ResultT](self, task_id: str, mutate: Callable[[StateT], ResultT]) -> ResultT:
        """Mutate a task's state under an exclusive lock, persisting the result.

        Args:
            task_id: The session or task identifier.
            mutate: Called with the task's current state, mutating it in place.

        Returns:
            Whatever the mutation returned.
        """
        with self._locked() as data:
            entry = data.get(task_id, {})
            state = self._parse(self._visible(task_id, entry))
            result = mutate(state)
            data[task_id] = self._written(task_id, entry, dataclasses.asdict(state))
        return result

    def consume(self, task_id: str, flag: str) -> bool:
        """Clear a boolean state field for a task, reporting whether it was set.

        Args:
            task_id: The session or task identifier.
            flag: The name of the boolean field to consume.

        Returns:
            True only for the first call after the field was set.
        """

        def clear(state: StateT) -> bool:
            was_set = bool(getattr(state, flag))
            setattr(state, flag, False)
            return was_set

        return self.update(task_id, clear)

    def claim(self, task_id: str, flag: str) -> bool:
        """Set a boolean state field for a task, reporting whether it was unset.

        Args:
            task_id: The session or task identifier.
            flag: The name of the boolean field to claim.

        Returns:
            True only for the first call for the task.
        """

        def set_flag(state: StateT) -> bool:
            was_unset = not getattr(state, flag)
            setattr(state, flag, True)
            return was_unset

        return self.update(task_id, set_flag)

    def update_all(self, mutate: Callable[[StateT], object]) -> None:
        """Mutate every task's state under an exclusive lock, persisting the result.

        Args:
            mutate: Called with each task's current state, mutating it in place.
        """
        with self._locked() as data:
            for task_id, entry in data.items():
                state = self._parse(self._visible(task_id, entry))
                mutate(state)
                data[task_id] = self._written(task_id, entry, dataclasses.asdict(state))

    def reset(self, task_id: str) -> None:
        """Clear the state entry for a task and every per-agent entry nested under it.

        Args:
            task_id: The session or task identifier.
        """
        prefix = f"{task_id}:"
        if not any(key == task_id or key.startswith(prefix) for key in self._raw_entries()):
            return
        with self._locked() as data:
            for key in [key for key in data if key == task_id or key.startswith(prefix)]:
                del data[key]

    def drain(self, task_id: str, *, finished_only: bool = False) -> list[StateT]:
        """Remove and return a task's state entry and the per-agent entries nested under it.

        The presence check runs before the lock, so draining an absent task creates no
        file and takes no lock. The task's own entry is always drained; with
        `finished_only`, per-agent entries of unfinished subagents stay in the file.

        Args:
            task_id: The session or task identifier.
            finished_only: Drain only the per-agent entries of finished subagents.

        Returns:
            The task's own state first, then its per-agent states in file order.
        """
        prefix = f"{task_id}:"
        if not any(key == task_id or key.startswith(prefix) for key in self._read_all()):
            return []
        from cline_hooks.state.finished import finished_keys  # ruff: ignore[import-outside-top-level]

        finished = finished_keys(task_id) if finished_only else None
        with self._locked() as data:
            keys = [task_id] if task_id in data else []
            keys += [key for key in data if key.startswith(prefix) and (finished is None or key in finished)]
            return [self._parse(self._visible(key, data.pop(key))) for key in keys]


@dataclasses.dataclass
class _Names:
    names: list[str] = dataclasses.field(default_factory=list)


class NameStore(PluginStateStore[_Names]):
    """Records names per task, in the order they were first recorded."""

    def __init__(self, filename: str) -> None:
        """Back the store with `filename` in the cline-hooks data directory."""
        super().__init__(filename, _Names)

    def add(self, task_id: str, name: str, *, repeat: bool = False) -> None:
        """Record a name for a task.

        Args:
            task_id: The session or task identifier.
            name: The name to record.
            repeat: Record the name again even where the task already has it.
        """

        def apply(state: _Names) -> None:
            if repeat or name not in state.names:
                state.names.append(name)

        self.update(task_id, apply)

    def names(self, task_id: str) -> list[str]:
        """Return the names recorded for a task, oldest first."""
        return self.get(task_id).names
