"""The paths a tool call changed."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, cast

from cline_hooks.core.parameters import ShellParameters, parameters_for
from cline_hooks.core.vocabulary import FILE_EDIT_TOOLS, CanonicalTool
from cline_hooks.handlers.commands import changed_targets, extract_commands, parse_command, resolve_target
from cline_hooks.handlers.search_scope import effective_cwd

if TYPE_CHECKING:
    from cline_hooks.core.models import PostToolUseFields
    from cline_hooks.core.parameters import FileEditParameters


def _real_path(path: str) -> str:
    """Return the path with its directory resolved, so a symlink the call made keeps its own name."""
    target = Path(path)
    return str(target.parent.resolve() / target.name)


def shell_changed_paths(command_line: str, cwd: str) -> list[str]:
    """Return the absolute paths of a shell command line's `changed_targets`.

    Returns:
        list[str]: The known paths, without those a shell variable or substitution hides.
    """
    import bashlex.errors  # ruff: ignore[import-outside-top-level]

    try:
        commands = extract_commands(parse_command(command_line))
    except (bashlex.errors.ParsingError, NotImplementedError):
        return []
    return [
        os.path.normpath(path)
        for index, command in enumerate(commands)
        for path in (resolve_target(file, effective_cwd(commands, index, cwd)) for file in changed_targets(command))
        if path is not None
    ]


def changed_paths(fields: PostToolUseFields, cwd: str) -> list[str]:
    """Return the paths a tool call changed.

    These are the paths the frontend saw change, a successful file edit's
    path, and a successful shell command's `shell_changed_paths`, which
    include gitignored files the frontend's snapshot cannot see.

    Returns:
        list[str]: The sorted absolute paths.
    """
    found = []
    if fields.toolName in FILE_EDIT_TOOLS and fields.success:
        path = cast("FileEditParameters", parameters_for(fields.toolName, fields.parameters)).path
        resolved = resolve_target(path, cwd) if path else None
        found = [_real_path(os.path.normpath(resolved))] if resolved else []
    elif fields.toolName == CanonicalTool.SHELL:
        command = ShellParameters.build(fields.parameters).command
        if fields.success and isinstance(command, str) and command.strip():
            found = [_real_path(path) for path in shell_changed_paths(command, cwd)]
    return sorted({*fields.changedPaths, *found})
