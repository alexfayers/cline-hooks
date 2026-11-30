"""Shared configuration for the cline-hooks package."""

from __future__ import annotations

import os


def agent_teams_enabled() -> bool:
    """Return whether agent teams are enabled for this session.

    Read from CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS, which the harness gates on
    presence rather than value, so any non-empty value counts as enabled.
    """
    return bool(os.environ.get("CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS", ""))


def get_push_block_markers() -> tuple[str, ...]:
    """Return directory/file names marking a workspace where `git push` is blocked, empty unless configured."""
    from cline_hooks.settings import load_settings  # ruff: ignore[import-outside-top-level]

    return tuple(marker.strip() for marker in load_settings().push_block_markers if marker.strip())


def get_max_memory_mb() -> int:
    """Return the data-segment (private writable memory) cap for one hook process, in megabytes."""
    from cline_hooks.settings import load_settings  # ruff: ignore[import-outside-top-level]

    return load_settings().max_memory_mb
