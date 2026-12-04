from __future__ import annotations

import math
import re
import shlex
from typing import TYPE_CHECKING

from cline_hooks.core.hook_kwargs import PreShellKwargs
from cline_hooks.core.plugin import HookResult, HooksPlugin
from cline_hooks.core.protocol import get_protocol
from cline_hooks.core.vocabulary import SHELL_TOOLS, PluginScope

if TYPE_CHECKING:
    import logging

_WATCH_COMMAND = re.compile(r"(?:^|[;&|(\n]\s*)(?:\S*/)?llm-prompts\s+watch\s", re.MULTILINE)
_SHELL_SYNTAX = frozenset("$`\\\n\r*?[]{}~")
_FOREGROUND_TIMEOUT_CEILING = 600
_WAIT_GUIDANCE = (
    f"A fork's watch MUST be one plain `llm-prompts watch ... --timeout {_FOREGROUND_TIMEOUT_CEILING}` or less "
    "in its own bash call, with no cd, chaining or redirects. Rerun it on exit 124. "
    "For a longer wait, hand the watch command back to the lead."
)


def _bounded_watch(command: str) -> bool:
    """Return whether `command` is one plain `llm-prompts watch` call with `--help` or a short `--timeout`."""
    if _SHELL_SYNTAX.intersection(command):
        return False
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        return False
    # shortcut: quoted operator or # tokens are detached too (fails safe),
    # tell quoted from bare tokens if that blocks a real watch
    if any(token.startswith("#") or not token.strip(lexer.punctuation_chars) for token in tokens):
        return False
    if tokens[1:2] != ["watch"] or tokens[0].rpartition("/")[2] != "llm-prompts":
        return False
    args = tokens[2 : tokens.index("--")] if "--" in tokens else tokens[2:]
    if "--help" in args or "-h" in args:
        return True
    timeout = ""
    for flag, following in zip(args, [*args[1:], ""], strict=False):
        name, equals, value = flag.partition("=")
        if len(name) > len("--") and "--timeout".startswith(name):
            timeout = value if equals else following
    try:
        seconds = float(timeout)
    except ValueError:
        return False
    return math.isfinite(seconds) and 0 <= seconds <= _FOREGROUND_TIMEOUT_CEILING


class ForkWatchPlugin(HooksPlugin):
    """Bundled plugin blocking a pi fork's `llm-prompts watch` call that could outlast the bounded foreground wait."""

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        """Block the fork's unbounded or composite watch call with how to wait instead.

        Returns:
            A blocking HookResult, or None.
        """
        spec = get_protocol().frontend_spec
        if hook_name != PluginScope.PRE_SHELL or spec is None or spec.name != "pi":
            return None
        call = PreShellKwargs.build(kwargs)
        if (
            not call.agent_id
            or call.tool_name not in SHELL_TOOLS
            or not _WATCH_COMMAND.search(call.command)
            or _bounded_watch(call.command)
        ):
            return None
        logger.debug("Blocked a fork's unbounded watch")
        return HookResult(block=_WAIT_GUIDANCE)
