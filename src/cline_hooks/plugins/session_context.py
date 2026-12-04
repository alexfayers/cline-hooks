from __future__ import annotations

from typing import TYPE_CHECKING, cast

from cline_hooks.core.plugin import HookResult, HooksPlugin
from cline_hooks.core.vocabulary import CanonicalHook
from cline_hooks.handlers.git_context import get_git_context
from cline_hooks.handlers.other_agents import get_other_agents

if TYPE_CHECKING:
    import logging


def _session_context_notes(**kwargs: object) -> HookResult | None:
    """Return the git context note and the other running agents note, where present.

    Args:
        **kwargs: The TaskStart/TaskResume dispatch kwargs (workspace_roots, task_id, ...).

    Returns:
        A HookResult carrying the notes, or None if neither applies.
    """
    workspace_roots = cast("list[str]", kwargs.get("workspace_roots") or [])
    session = str(kwargs.get("task_id") or "").removesuffix(f":{kwargs.get('agent_id')}")
    notes = [note for note in (get_git_context(workspace_roots), get_other_agents(session)) if note is not None]
    return HookResult(notes=notes) if notes else None


class SessionContextPlugin(HooksPlugin):
    """Bundled plugin surfacing informational session-context notes."""

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        """Dispatch TaskStart and TaskResume events to the session-context notes.

        Args:
            hook_name: The hook or plugin-scope name.
            logger: This plugin's hook-scoped child logger.
            **kwargs: Hook-specific keyword arguments.

        Returns:
            A HookResult carrying the session-context notes, or None.
        """
        if hook_name in {CanonicalHook.TASK_START, CanonicalHook.TASK_RESUME}:
            result = _session_context_notes(**kwargs)
            if result is not None:
                logger.debug("Returned session context notes")
            return result
        return None
