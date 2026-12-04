from __future__ import annotations

import contextlib
from dataclasses import dataclass
import random
import re
from typing import TYPE_CHECKING

from cline_hooks.core.git import is_repo_root, run_git
from cline_hooks.core.parameters import ShellParameters
from cline_hooks.core.plugin import HookResult, HooksPlugin, is_subagent
from cline_hooks.core.protocol import get_protocol
from cline_hooks.core.state import PluginStateStore, counter
from cline_hooks.core.timing import local_now
from cline_hooks.core.vocabulary import (
    FILE_EDIT_TOOLS,
    NO_RESET_TASK_START_SOURCES,
    SHELL_TOOLS,
    CanonicalHook,
    CanonicalTool,
    PluginScope,
)
from cline_hooks.handlers.ai_tells import ai_tell_message, find_ai_tells
from cline_hooks.plugins.delegation import is_read_only_command
from cline_hooks.state.agents import agent_use_count
from cline_hooks.state.finished import live_keys
from cline_hooks.state.memory import memory_available, memory_clause
from cline_hooks.state.retrospective import record_session
from cline_hooks.state.skills import is_wrap_up_skill

if TYPE_CHECKING:
    import logging


@dataclass
class _TurnsState:
    """Per-session turn count, edit and ask flags, and whether subagents ran at the last Stop."""

    count: int = counter()
    edited: bool = False
    title_unreadable_noted: bool = False
    asked: bool = False
    awaiting_delegates: bool = False


_store: PluginStateStore[_TurnsState] = PluginStateStore("turns-state.json", _TurnsState)

_AGENT_NUDGE_THRESHOLD = 50


def increment(task_id: str) -> int:
    """Increment and return the turn count for a session.

    Args:
        task_id: The session or task identifier.

    Returns:
        The new turn count after incrementing.
    """

    def bump(state: _TurnsState) -> int:
        state.count += 1
        return state.count

    return _store.update(task_id, bump)


def should_nudge_agents(turn_count: int, agent_count: int) -> bool:
    """Check whether to nudge for more subagent fan-out, based on usage rate.

    Checked every AGENT_NUDGE_THRESHOLD turns, targeting roughly one subagent
    per checkpoint, so it re-fires in a session that fanned out early and then
    ran on sequentially.

    Args:
        turn_count: The current turn count.
        agent_count: The number of subagent invocations recorded this session.

    Returns:
        True if an agent fan-out nudge should be shown.
    """
    if turn_count < _AGENT_NUDGE_THRESHOLD or turn_count % _AGENT_NUDGE_THRESHOLD != 0:
        return False
    return agent_count < turn_count // _AGENT_NUDGE_THRESHOLD


def mark_edited(task_id: str) -> None:
    """Record that a session has made a file edit.

    Args:
        task_id: The session or task identifier.
    """

    def mark(state: _TurnsState) -> None:
        state.edited = True

    _store.update(task_id, mark)


def has_edited(task_id: str) -> bool:
    """Check whether a session has made a file edit.

    Args:
        task_id: The session or task identifier.

    Returns:
        True if the session has edited a file.
    """
    return _store.get(task_id).edited


def _set_asked(task_id: str, *, asked: bool) -> None:
    """Record whether the session called the ask tool since the last user prompt.

    Args:
        task_id: The session or task identifier.
        asked: True once the ask tool runs, False at each user prompt.
    """

    def mark(state: _TurnsState) -> None:
        state.asked = asked

    _store.update(task_id, mark)


def reset(task_id: str) -> None:
    """Clear the turn count and edit record for a session.

    Args:
        task_id: The session or task identifier.
    """
    _store.reset(task_id)


_COMMIT_REMINDER = (
    "COMMIT REMINDER: There are a large number of uncommitted changes. "
    "SHOULD commit your work now to keep changes manageable."
)
_COMMIT_LINE_THRESHOLD = 200

_RETRO_THRESHOLD = 5
_RETRO_REMINDER = (
    "You have completed {count} sessions since your last /retrospective. "
    "SHOULD run it to capture learnings across recent sessions."
)

_UNASKED_QUESTION_NUDGE = (
    "UNASKED QUESTION - USE THE ASK TOOL: This turn ends on a question, but no {tools} call ran. "
    "MUST ask the user through {tools}, or carry on without asking."
)
_TRAILING_MARKUP = " \t\r\n*_"

_DELEGATES_STOPPED_NUDGE = (
    "DELEGATES STOPPED: No subagent is running any more, though some were when an earlier turn of yours ended. "
    "MUST check that each one reported back and finished its task, and restart any that stopped early."
)

_LATE_NIGHT_START = 22
_EARLY_MORNING_END = 6
_INFO_REMINDER_CHANCE = 0.05
_SIDE_REQUEST_REMINDER_CHANCE = 0.05

_DISMISSAL_PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\bpre-?existing (error|issue|bug|failure|problem)",
        r"\b(error|issue|bug|failure|problem) (is|was) pre-?existing\b",
        r"\bnot (caused|related to|introduced) by (my|this) (change|fix|commit|edit)",
        r"\bunrelated to (my|this|the current) change\b",
        r"\bnot something (i|we) (need|have) to fix\b",
        r"\bout of scope for this (change|fix|task)\b",
    ]
]

_DISMISSAL_NUDGE = (
    "DISMISSED ISSUE DETECTED: You described a problem as pre-existing/unrelated instead of "
    "fixing it. Unless the user has explicitly told you not to, MUST log a follow-up now "
    "(a {memory}TODO) so it isn't lost."
)

_CORRECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\byou should\b",
        r"\bdon'?t\b",
        r"\bplease don'?t\b",
        r"\bstop doing\b",
        r"\bplease stop\b",
        r"\bstop it\b(?! from)",
        r"^\W*stop\W*$",
        r"\bfrom now on\b",
        r"\bin future\b",
        r"\bgoing forward\b",
        r"\bcorrection\b",
        r"\bwrong\b",
        r"\bthat'?s not\b",
        r"\bnot like that\b",
        r"\bwhy didn'?t you\b",
        r"\byou keep\b",
        r"\byou always\b",
        r"\byou never\b",
    ]
]

_INFO_PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\bactually\b",
        r"\bremember that\b",
        r"\balways\b",
        r"\bnever\b",
        r"\bprefer\b",
        r"\bi prefer\b",
        r"\bnote that\b",
        r"\bremember (to|this|that|how)\b",
    ]
]

_CORRECTION_REMINDER = (
    "CORRECTION DETECTED: The user is correcting your behavior. "
    "{memory}MUST apply it and reply briefly. "
    "MUST ask about a rule or skill change ONLY where the correction is a repeatable behaviour "
    "that would apply to every user."
)

_AGENT_NUDGE_REMINDER = (
    "FAN-OUT CHECK: {turns} turns in and subagent use is lagging behind this session's length. "
    "Where non-trivial work is left, MUST parallelise with subagents (research, independent edits, verification) "
    "rather than work sequentially."
)

_INFO_REMINDER = "REMINDER: Persist to memory any new information, preferences or decisions."

_SIDE_REQUEST_REMINDER = (
    "REMINDER: Track any untracked user side-request (task/ entity + checklist entry), per the todos rule."
)

_TITLE_NUDGE_INTERVAL = 20
_TITLE_NUDGE = (
    "This session has no title. SHOULD ask the user to set one with `{command}`, so they can find the session again."
)
_TITLE_UNREADABLE_NOTE = "The session title cannot be checked: the hooks cannot read this session's transcript."

_LATE_EARLY_WARNING = "You're working late/early. MUST double-check before committing or making major changes."


def _parse_diff_stat_line(line: str) -> int:
    """Extract inserted+deleted line count from a single git diff --stat output line.

    Args:
        line: A single line from git diff --stat output.

    Returns:
        Total line count for this stat line.
    """
    total = 0
    for part in line.split(","):
        stripped = part.strip()
        if "insertion" in stripped or "deletion" in stripped:
            with contextlib.suppress(ValueError, IndexError):
                total += int(stripped.split()[0])
    return total


def _get_diff_line_count(workspace_roots: list[str]) -> int:
    """Return total added+removed lines in the working tree of the first valid repo.

    Args:
        workspace_roots: Workspace root paths to search for a git repo.

    Returns:
        Total diff line count, or 0 if no repo or no diff.
    """
    for root in workspace_roots:
        diff = run_git(root, "diff", "--stat", "HEAD") if is_repo_root(root) else None
        if diff is not None:
            return sum(_parse_diff_stat_line(line) for line in diff.splitlines())
    return 0


def _contains_dismissal_signal(message: str) -> bool:
    """Check if the assistant's last message dismisses an issue instead of fixing it.

    Args:
        message: The assistant's last response text.

    Returns:
        True if the message matches any dismissal-signal pattern.
    """
    return any(pattern.search(message) for pattern in _DISMISSAL_PATTERNS)


def _contains_correction_signal(message: str) -> bool:
    """Check if a user message contains signals that the user is correcting behavior.

    Returns:
        True if the message matches any correction-signal pattern.
    """
    return any(pattern.search(message) for pattern in _CORRECTION_PATTERNS)


def _contains_info_signal(message: str) -> bool:
    """Check if a user message contains signals that new information should be persisted.

    Returns:
        True if the message matches any info-signal pattern.
    """
    return any(pattern.search(message) for pattern in _INFO_PATTERNS)


def _mark_shell_edit(task_id: str, tool_name: str, parameters: object) -> None:
    """Record an edit when a shell tool call runs a command that is not read-only.

    Args:
        task_id: The session or task identifier.
        tool_name: The tool name as reported by the frontend.
        parameters: The tool parameters.
    """
    if tool_name not in SHELL_TOOLS or not isinstance(parameters, dict):
        return
    command = ShellParameters.build(parameters).command
    if isinstance(command, str) and not is_read_only_command(command):
        mark_edited(task_id)


def _title_note(task_id: str, turn_count: int, transcript_path: object) -> list[str]:
    """Return the title nudge owed on the first prompt and every interval after, while no title is set.

    Args:
        task_id: The session or task identifier.
        turn_count: This prompt's turn count in the session.
        transcript_path: The payload's transcript path.

    Returns:
        The nudge, the one-off unreadable-transcript note, or nothing.
    """
    reader = get_protocol().transcript
    if not reader.title_command or not isinstance(transcript_path, str) or not transcript_path:
        return []
    if turn_count % _TITLE_NUDGE_INTERVAL != 1:
        return []
    title = reader.session_title(transcript_path)
    if title is None:
        if _store.get(task_id).title_unreadable_noted:
            return []

        def mark(state: _TurnsState) -> None:
            state.title_unreadable_noted = True

        _store.update(task_id, mark)
        return [_TITLE_UNREADABLE_NOTE]
    return [] if title else [_TITLE_NUDGE.format(command=reader.title_command)]


def _delegates_went_quiet(task_id: str) -> bool:
    """Record whether the lead's turn ends with subagents running, and spot when they have all stopped.

    Args:
        task_id: The lead session's identifier.

    Returns:
        True once, at the first lead Stop with no subagent live after a lead Stop that had one.
    """
    running = bool(live_keys(task_id))

    def mark(state: _TurnsState) -> bool:
        went_quiet = state.awaiting_delegates and not running
        state.awaiting_delegates = running
        return went_quiet

    return _store.update(task_id, mark)


class NudgesPlugin(HooksPlugin):
    """Assorted reminders: commit size, retrospective, dismissals, and prompt nudges."""

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        """Dispatch to the per-scope reminder builder.

        Args:
            hook_name: The hook event or plugin-scope name.
            logger: This plugin's hook-scoped child logger.
            **kwargs: Hook-specific keyword arguments.

        Returns:
            A HookResult carrying any reminders, or None.
        """
        if hook_name == CanonicalHook.POST_TOOL_USE:
            return self._post_tool_use(logger, kwargs)
        if hook_name == PluginScope.TOOL_FAILED:
            task_id = kwargs.get("task_id")
            tool_name = kwargs.get("tool_name")
            if isinstance(task_id, str) and isinstance(tool_name, str) and not is_subagent(kwargs):
                _mark_shell_edit(task_id, tool_name, kwargs.get("parameters"))
            return None
        if hook_name == CanonicalHook.STOP:
            return self._stop(logger, kwargs)
        if hook_name == CanonicalHook.USER_PROMPT_SUBMIT:
            return self._user_prompt_submit(logger, kwargs)
        if hook_name == CanonicalHook.TASK_START:
            task_id = kwargs.get("task_id")
            source = kwargs.get("source")
            if isinstance(task_id, str) and source not in NO_RESET_TASK_START_SOURCES:
                reset(task_id)
            return None
        if hook_name == CanonicalHook.TASK_COMPLETE:
            task_id = kwargs.get("task_id")
            if isinstance(task_id, str):
                reset(task_id)
            return None
        if hook_name == CanonicalHook.SUBAGENT_STOP:
            task_id = kwargs.get("task_id")
            if is_subagent(kwargs) and isinstance(task_id, str):
                reset(task_id)
            return None
        return None

    def _post_tool_use(self, logger: logging.Logger, kwargs: dict[str, object]) -> HookResult | None:
        """Build the commit-size and retrospective reminders for a tool call.

        Args:
            logger: This plugin's hook-scoped child logger.
            kwargs: Hook-specific keyword arguments.

        Returns:
            A HookResult with any reminders, or None.
        """
        tool_name = kwargs.get("tool_name")
        task_id = kwargs.get("task_id")
        parameters = kwargs.get("parameters")
        workspace_roots = kwargs.get("workspace_roots")
        if not isinstance(tool_name, str) or not isinstance(task_id, str):
            return None
        notes: list[str] = []
        if not is_subagent(kwargs):
            if tool_name == CanonicalTool.ASK_USER:
                _set_asked(task_id, asked=True)
            if tool_name in FILE_EDIT_TOOLS:
                mark_edited(task_id)
                if isinstance(workspace_roots, list):
                    diff_lines = _get_diff_line_count(workspace_roots)
                    if diff_lines > _COMMIT_LINE_THRESHOLD:
                        notes.append(f"{_COMMIT_REMINDER} ({diff_lines} lines changed)")
            else:
                _mark_shell_edit(task_id, tool_name, parameters)
            if isinstance(parameters, dict) and is_wrap_up_skill(tool_name, parameters):
                count = record_session(task_id)
                if count is not None and count >= _RETRO_THRESHOLD:
                    notes.append(_RETRO_REMINDER.format(count=count))
        if notes:
            logger.debug("Fired post-tool-use reminder(s)")
        return HookResult(notes=notes) if notes else None

    def _stop(self, logger: logging.Logger, kwargs: dict[str, object]) -> HookResult | None:
        """Build the dismissed-issue, unasked-question, AI-tell and delegates-stopped nudges for a turn's end.

        Args:
            logger: This plugin's hook-scoped child logger.
            kwargs: Hook-specific keyword arguments.

        Returns:
            A HookResult with the nudge, or None.
        """
        transcript_path = kwargs.get("transcript_path")
        protocol = get_protocol()
        task_id = str(kwargs.get("task_id", ""))
        notes: list[str] = []
        if isinstance(transcript_path, str) and _contains_dismissal_signal(
            protocol.transcript.turn_assistant_text(transcript_path)
        ):
            logger.debug("Fired dismissed-issue nudge")
            memory = memory_clause(task_id, "memory task/ entity or ")
            notes.append(_DISMISSAL_NUDGE.format(memory=memory))
        last_message = str(kwargs.get("last_assistant_message", ""))
        if tells := find_ai_tells(last_message):
            logger.debug("Fired AI-tell nudge")
            notes.append(f"{ai_tell_message(tells)} SHOULD avoid them in later messages.")
        ask_tools = [name for name, tool in protocol.tool_map.items() if tool == CanonicalTool.ASK_USER]
        if (
            ask_tools
            and last_message.rstrip(_TRAILING_MARKUP).endswith("?")
            and not is_subagent(kwargs)
            and not _store.get(task_id).asked
        ):
            logger.debug("Fired unasked-question nudge")
            notes.append(_UNASKED_QUESTION_NUDGE.format(tools=" or ".join(ask_tools)))
        if not is_subagent(kwargs) and _delegates_went_quiet(task_id):
            logger.debug("Fired delegates-stopped nudge")
            notes.append(_DELEGATES_STOPPED_NUDGE)
        return HookResult(notes=notes) if notes else None

    def _user_prompt_submit(self, logger: logging.Logger, kwargs: dict[str, object]) -> HookResult | None:
        """Build the session-length, fan-out, timing, and signal reminders.

        Args:
            logger: This plugin's hook-scoped child logger.
            kwargs: Hook-specific keyword arguments.

        Returns:
            A HookResult with any reminders, or None.
        """
        task_id = kwargs.get("task_id")
        message = kwargs.get("message")
        if not isinstance(task_id, str) or not isinstance(message, str):
            return None
        notes: list[str] = []
        _set_asked(task_id, asked=False)
        turn_count = increment(task_id)
        if should_nudge_agents(turn_count, agent_use_count(task_id)):
            notes.append(_AGENT_NUDGE_REMINDER.format(turns=turn_count))
        hour = local_now().hour
        if hour >= _LATE_NIGHT_START or hour < _EARLY_MORNING_END:
            notes.append(_LATE_EARLY_WARNING)
        if _contains_correction_signal(message):
            if not is_subagent(kwargs):
                memory = memory_clause(
                    task_id, "MUST persist the correction to memory silently, without mentioning it in the reply. "
                )
                notes.append(_CORRECTION_REMINDER.format(memory=memory))
        elif (
            (_contains_info_signal(message) or random.random() < _INFO_REMINDER_CHANCE)
            and _store.get(task_id).edited
            and memory_available(task_id)
        ):
            notes.append(_INFO_REMINDER)
        if random.random() < _SIDE_REQUEST_REMINDER_CHANCE:
            notes.append(_SIDE_REQUEST_REMINDER)
        if not is_subagent(kwargs):
            notes.extend(_title_note(task_id, turn_count, kwargs.get("transcript_path")))
        if notes:
            logger.debug("Fired user-prompt-submit reminder(s)")
        return HookResult(notes=notes) if notes else None
