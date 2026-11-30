"""The shared path contract: one XDG folder per tool and kind, or one test root for every tool.

llm-prompts, cline-hooks and mcp-memory each keep a copy of this module.
Every copy MUST stay identical.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT_ENV = "LLM_PROMPTS_HOME"
KINDS = ("config", "data", "state", "cache")
_XDG_HOMES = {
    "config": ("XDG_CONFIG_HOME", ".config"),
    "data": ("XDG_DATA_HOME", ".local/share"),
    "state": ("XDG_STATE_HOME", ".local/state"),
    "cache": ("XDG_CACHE_HOME", ".cache"),
}


def _check_kind(kind: str) -> None:
    if kind not in KINDS:
        raise ValueError(f"unknown path kind {kind!r}, expected one of {KINDS}")


def _kind_home(kind: str, home: Path | None) -> Path:
    """Return the XDG base folder of ``kind``, or its default under ``home`` when one is given."""
    variable, default = _XDG_HOMES[kind]
    if home is None and (value := os.environ.get(variable)):
        return Path(value)
    return (home or Path.home()) / default


def root(*, home: Path | None = None) -> Path:
    """Return the folder that holds every tool's folders before they moved to the XDG folders.

    It is ``$LLM_PROMPTS_HOME``, else ``llm-prompts`` in the data home, on every platform.
    With ``home``, it is ``.local/share/llm-prompts`` under ``home``, and no variable is read.
    It is also the ``data`` folder of llm-prompts, so it MUST NOT be removed. Only the
    `old_tool_dir` folders of other tools may be cleaned up.
    """
    if home is None and (override := os.environ.get(ROOT_ENV)):
        return Path(override).expanduser()
    return _kind_home("data", home) / "llm-prompts"


def tool_dir(tool: str, kind: str, *, home: Path | None = None) -> Path:
    """Return the ``kind`` folder of ``tool``.

    It is ``$LLM_PROMPTS_HOME/<tool>/<kind>`` when that variable is set. Otherwise it is ``<tool>``
    in ``$XDG_CONFIG_HOME``, ``$XDG_DATA_HOME``, ``$XDG_STATE_HOME`` or ``$XDG_CACHE_HOME``, else in
    ``~/.config``, ``~/.local/share``, ``~/.local/state`` or ``~/.cache``, on every platform.
    With ``home``, it is the default folder under ``home``, and no variable is read.

    Raises:
        ValueError: ``kind`` is not one of `KINDS`.
    """
    _check_kind(kind)
    if home is None and os.environ.get(ROOT_ENV):
        return root() / tool / kind
    return _kind_home(kind, home) / tool


def old_tool_dir(tool: str, kind: str, *, home: Path | None = None) -> Path:
    """Return the ``kind`` folder of ``tool`` under `root`, where it was before the XDG folders.

    It is the same folder as `tool_dir` when ``$LLM_PROMPTS_HOME`` is set. After a migration,
    only these folders may be cleaned up, and only when they differ from `tool_dir`.
    `root` itself is never cleaned up.

    Raises:
        ValueError: ``kind`` is not one of `KINDS`.
    """
    _check_kind(kind)
    return root(home=home) / tool / kind
