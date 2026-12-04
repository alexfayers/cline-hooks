from __future__ import annotations

from typing import TYPE_CHECKING

from cline_hooks.core.plugin import HookResult, HooksPlugin, is_subagent
from cline_hooks.core.vocabulary import CanonicalHook, PluginScope
from cline_hooks.plugins.nudges import has_edited
from cline_hooks.state.memory import has_memory_writes, memory_available
from cline_hooks.state.skills import is_session_end_skill

if TYPE_CHECKING:
    import logging

_FAILURE_PERSIST_NOTE = (
    "Failed tool call `{tool}`: {error}. If your own mistake caused it, fix it, then persist the mistake and the fix "
    "to memory in your next call (and propose a rule/skill change where it shows a missing process step)."
)
_ERROR_PREVIEW_CHARS = 200
# Error lines of a guard or hook that stopped the call on purpose.
_GUARD_STOP_MARKERS = (
    "ran inline since the last fork or checkpoint",
    "WRONG SCOPE",
    "Tool execution was blocked",
)


def _failure_note(tool_name: object, tool_result: object) -> str | None:
    """Return the persist-to-memory note for a failed call, or None where a guard stopped it on purpose."""
    result = tool_result if isinstance(tool_result, str) else ""
    error = next((line.strip() for line in result.splitlines() if line.strip()), "no error text")
    if any(marker in error for marker in _GUARD_STOP_MARKERS):
        return None
    return _FAILURE_PERSIST_NOTE.format(tool=tool_name, error=error[:_ERROR_PREVIEW_CHARS].rstrip("."))


_MEMORY_WARNING = (
    "WARNING: No memory writes have been made this session. "
    "You MUST persist your work to memory NOW before completing. "
    "Knowledge not persisted is permanently lost."
)


class PersistencePlugin(HooksPlugin):
    """Nudges toward memory persistence on tool failure and at session end."""

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        """Emit a persist-to-memory nudge on tool failure or session end.

        Args:
            hook_name: The hook event or plugin-scope name.
            logger: This plugin's hook-scoped child logger.
            **kwargs: Hook-specific keyword arguments.

        Returns:
            A HookResult carrying the relevant nudge, or None.
        """
        task_id = kwargs.get("task_id")
        if is_subagent(kwargs) or not isinstance(task_id, str) or not memory_available(task_id):
            return None
        if hook_name == PluginScope.TOOL_FAILED:
            note = _failure_note(kwargs.get("tool_name"), kwargs.get("tool_result"))
            if note is None:
                return None
            logger.debug("Fired persist-to-memory nudge after tool failure")
            return HookResult(notes=[note])
        if hook_name == CanonicalHook.POST_TOOL_USE:
            tool_name = kwargs.get("tool_name")
            parameters = kwargs.get("parameters")
            if not (isinstance(tool_name, str) and isinstance(parameters, dict)):
                return None
            if is_session_end_skill(tool_name, parameters) and has_edited(task_id) and not has_memory_writes(task_id):
                logger.debug("Fired no-memory-writes warning at session end")
                return HookResult(notes=[_MEMORY_WARNING])
        return None
