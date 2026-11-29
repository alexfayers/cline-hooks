from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from cline_hooks.core.parameters import ShellParameters
from cline_hooks.core.plugin import HookResult, HooksPlugin, collect_contributions, hookimpl, hookspec
from cline_hooks.core.vocabulary import SHELL_TOOLS, CanonicalHook, PluginScope
from cline_hooks.handlers.commands import extract_commands, parse_command

if TYPE_CHECKING:
    import logging

    from cline_hooks.handlers.commands import ParsedCommand

DEFAULT_BUILD_COMMANDS = frozenset({"just", "pnpm", "npm", "pytest", "flutter", "dart"})
_NON_BUILD_FLAGS = frozenset({"--help", "--version"})


class BuildToolsSpec:
    """Extension point for contributing build tool command names."""

    @hookspec
    def build_commands(self) -> frozenset[str]:
        """Return command names that are considered build tools.

        Returns:
            frozenset of command name strings.
        """
        raise NotImplementedError


def all_build_commands() -> frozenset[str]:
    """Return the union of the build commands every plugin contributes.

    Returns:
        frozenset of command name strings; empty if nothing contributes.
    """
    return frozenset().union(*collect_contributions(BuildToolsSpec.build_commands, frozenset))


def is_build_invocation(cmd: ParsedCommand | None) -> bool:
    """Return True when the command runs a build tool and is not a help or version query."""
    return cmd is not None and cmd.name in all_build_commands() and _NON_BUILD_FLAGS.isdisjoint(cmd.flags)


def _names_a_build(command: str) -> bool:
    """Return True when a shell command runs a build tool, directly or through a wrapper.

    A wrapper such as `timeout`, `uv run`, `xargs` or `bash -c` keeps its own name as the
    command name, so every word counts, and a word holding a script is parsed in turn.
    A command that does not parse falls back to its whitespace-split words, since a missed
    build failure costs more than a stray notice.
    """
    import bashlex.errors  # ruff: ignore[import-outside-top-level]

    builds = all_build_commands()
    try:
        commands = extract_commands(parse_command(command))
    except (bashlex.errors.ParsingError, NotImplementedError):
        words = command.split()
        return _NON_BUILD_FLAGS.isdisjoint(words) and any(Path(word).name in builds for word in words)
    for cmd in commands:
        if not _NON_BUILD_FLAGS.isdisjoint(cmd.flags):
            continue
        for word in (cmd.name, *cmd.words):
            if Path(word).name in builds or (" " in word and _names_a_build(word)):
                return True
    return False


def _runs_build(tool_name: object, parameters: object) -> bool:
    """Return True when a shell tool call's command runs a build tool."""
    if tool_name not in SHELL_TOOLS or not isinstance(parameters, dict):
        return False
    return _names_a_build(ShellParameters.build(parameters).command)


class BuildToolsPlugin(HooksPlugin):
    """Recognises standard build tool commands and alerts on build failures."""

    hookspecs = BuildToolsSpec

    @hookimpl
    def build_commands(self) -> frozenset[str]:
        """Return the standard set of build tool command names.

        Returns:
            frozenset containing just, pnpm, npm, pytest, flutter, and dart.
        """
        return DEFAULT_BUILD_COMMANDS

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        """Alert when a build tool's PostToolUse or ToolFailed shell result reports a build failure.

        Args:
            hook_name: The hook event name.
            logger: This plugin's hook-scoped child logger.
            **kwargs: Hook-specific keyword arguments.

        Returns:
            A HookResult alerting on a build failure, otherwise None.
        """
        if hook_name not in {CanonicalHook.POST_TOOL_USE, PluginScope.TOOL_FAILED}:
            return None
        tool_result = kwargs.get("tool_result")
        if not (isinstance(tool_result, str) and "BUILD FAILED" in tool_result):
            return None
        if _runs_build(kwargs.get("tool_name"), kwargs.get("parameters")):
            logger.debug("Detected build failure in tool result")
            return HookResult(notes=["The build failed! It did NOT pass. It FAILED!!"])
        return None
