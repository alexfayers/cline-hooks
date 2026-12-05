"""Claude Code's transcript reader: its per-turn JSONL conversation log."""

from __future__ import annotations

from itertools import islice
import json
import logging
from pathlib import Path
from typing import Any

from cline_hooks.core.transcript import TranscriptReader, latest_entry_field
from cline_hooks.frontends.claude_code.install import home_dir

logger = logging.getLogger("hooks")

_TEAMMATE_PROBE_LINES = 50

_REPORT_TOOLS = frozenset({"SubagentHandback", "SendMessage"})


class ClaudeCodeTranscriptReader(TranscriptReader):
    """Reads Claude Code's JSONL transcript, one JSON entry per line."""

    title_command = "/rename"

    def context_tokens(self, transcript_path: str) -> int | None:
        """Return the current context-token count from a transcript file.

        Reads the transcript JSONL and finds the last main-thread (non-sidechain)
        assistant message carrying usage data. The most recent assistant call's
        input + cache-read + cache-creation tokens are exactly the context that was
        sent to the model, so the last such entry reflects current context size.

        Args:
            transcript_path: Path to the transcript JSONL file.

        Returns:
            The context-token count, or None if the file is unreadable or contains
            no main-thread assistant message with usage data.
        """
        latest_usage = _latest_usage(transcript_path, main_thread_only=True)
        if latest_usage is None:
            return None
        return _sum_context_fields(latest_usage)

    def subagent_context_tokens(self, transcript_path: str, agent_id: str) -> int | None:
        """Return the context-token count from a subagent's own transcript file.

        A subagent's transcript lives at `<transcript_path with .jsonl stripped>
        /subagents/agent-<agent_id>.jsonl`. Every entry in it is a sidechain
        entry, so unlike `context_tokens` this reads the last assistant usage
        without excluding sidechain entries.

        Args:
            transcript_path: Path to the main session's transcript JSONL file.
            agent_id: The subagent's own agent id.

        Returns:
            The token count, or None if the subagent's transcript file does
            not exist or carries no assistant message with usage data.
        """
        latest_usage = _latest_usage(str(_subagent_path(transcript_path, agent_id)), main_thread_only=False)
        if latest_usage is None:
            return None
        return _sum_context_fields(latest_usage)

    def session_title(self, transcript_path: str) -> str | None:
        """Return the latest `/rename` title, skipping the automatic `ai-title` entries.

        Args:
            transcript_path: Path to the transcript JSONL file.

        Returns:
            The title, "" if none is set, or None if the file is unreadable.
        """
        return latest_entry_field(transcript_path, "custom-title", "customTitle")

    def is_teammate(self, transcript_path: str) -> bool:
        """Return True if the transcript's first message entry carries a team and agent name.

        Args:
            transcript_path: Path to the transcript JSONL file.

        Returns:
            True for a teammate transcript, False if the file is unreadable or
            no message entry within the first lines names a team and agent.
        """
        return self._team_name(transcript_path) is not None

    def team_lead_session_id(self, transcript_path: str) -> str | None:
        """Return the `leadSessionId` in the team config of the transcript's team.

        Args:
            transcript_path: Path to the teammate's transcript JSONL file.

        Returns:
            The lead's session id, or None if the transcript is not a teammate's
            or the team config is unreadable or names no lead.
        """
        team_name = self._team_name(transcript_path)
        if team_name is None:
            return None
        try:
            config = json.loads((home_dir() / "teams" / team_name / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        lead = config.get("leadSessionId") if isinstance(config, dict) else None
        return lead if isinstance(lead, str) and lead else None

    @staticmethod
    def _team_name(transcript_path: str) -> str | None:
        try:
            with Path(transcript_path).open(encoding="utf-8") as handle:
                for line in islice(handle, _TEAMMATE_PROBE_LINES):
                    entry = _parse_entry(line)
                    if entry is not None and entry.get("type") in {"user", "assistant"}:
                        team_name = entry.get("teamName")
                        named = team_name and entry.get("agentName") and isinstance(team_name, str)
                        return team_name if named else None
        except OSError:
            return None
        return None

    def subagent_report(self, transcript_path: str, agent_id: str) -> str:
        """Return the last report a subagent wrote in its own transcript file.

        The report is the input message of the subagent's last SubagentHandback
        tool call, else of its last SendMessage tool call.

        Args:
            transcript_path: Path to the main session's or a subagent's transcript JSONL file.
            agent_id: The subagent's own agent id.

        Returns:
            The report text, or "" if the subagent's transcript is unreadable or
            holds no such message.
        """
        reports: dict[str, str] = {}
        try:
            with _subagent_path(transcript_path, agent_id).open(encoding="utf-8") as handle:
                for line in handle:
                    entry = _parse_entry(line)
                    if entry is not None:
                        reports.update(_report_messages(entry))
        except OSError:
            return ""
        return reports.get("SubagentHandback") or reports.get("SendMessage") or ""

    def turn_assistant_text(self, transcript_path: str) -> str:
        """Return this turn's main-thread assistant text from a transcript.

        Finds the last real user-authored prompt (skipping user entries that are
        only tool-result feedback) and joins every main-thread assistant text
        block written since then, so a dismissal made earlier in a multi-tool-call
        turn is caught, not just the final message.

        Args:
            transcript_path: Path to the transcript JSONL file.

        Returns:
            Newline-joined assistant text since the last user prompt, or "" if
            the file is unreadable, empty, or has no assistant text.
        """
        entries: list[dict[str, Any]] = []
        try:
            with Path(transcript_path).open(encoding="utf-8") as handle:
                for line in handle:
                    entry = _parse_entry(line)
                    if entry is not None:
                        entries.append(entry)
        except OSError:
            return ""

        last_user_index = -1
        for index, entry in enumerate(entries):
            if _is_user_prompt(entry):
                last_user_index = index

        texts: list[str] = []
        for entry in entries[last_user_index + 1 :]:
            if entry.get("type") != "assistant" or entry.get("isSidechain"):
                continue
            message = entry.get("message")
            if not isinstance(message, dict):
                continue
            content = message.get("content")
            if not isinstance(content, list):
                continue
            texts.extend(
                block["text"]
                for block in content
                if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
            )

        return "\n".join(texts)


def _subagent_path(transcript_path: str, agent_id: str) -> Path:
    """Return the path of a subagent's own transcript file.

    Args:
        transcript_path: Path to the main session's transcript, or to a transcript already under `subagents/`.
        agent_id: The subagent's own agent id.

    Returns:
        The subagent's `agent-<agent_id>.jsonl` path.
    """
    path = Path(transcript_path)
    subagents_dir = path.parent if path.parent.name == "subagents" else path.with_suffix("") / "subagents"
    return subagents_dir / f"agent-{agent_id}.jsonl"


def _report_messages(entry: dict[str, Any]) -> dict[str, str]:
    """Collect the string report messages of an assistant entry's report tool calls.

    Returns:
        Each report tool's name mapped to the input message it was last called with.
    """
    message = entry.get("message")
    content = message.get("content") if entry.get("type") == "assistant" and isinstance(message, dict) else None
    if not isinstance(content, list):
        return {}
    return {
        block["name"]: block["input"]["message"]
        for block in content
        if isinstance(block, dict)
        and block.get("type") == "tool_use"
        and block.get("name") in _REPORT_TOOLS
        and isinstance(block.get("input"), dict)
        and isinstance(block["input"].get("message"), str)
    }


def _parse_entry(line: str) -> dict[str, Any] | None:
    """Parse a single JSONL line, or None if it isn't a JSON object.

    Returns:
        The parsed entry, or None if the line is not valid JSON or not an object.
    """
    try:
        entry = json.loads(line)
    except (json.JSONDecodeError, ValueError):
        return None
    return entry if isinstance(entry, dict) else None


def _sum_context_fields(usage: dict[str, Any]) -> int:
    """Sum the token fields that make up the context sent to the model.

    Returns:
        The total context tokens across every integer field present.
    """
    total = 0
    for key in (
        "input_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
    ):
        value = usage.get(key)
        if isinstance(value, int):
            total += value
    return total


def _is_user_prompt(entry: dict[str, Any]) -> bool:
    """Check whether a transcript entry is a real user-authored prompt.

    A tool-result being fed back to the model is also a "user" entry, so it
    must be excluded to find the actual turn boundary.

    Args:
        entry: A parsed transcript JSONL entry.

    Returns:
        True if the entry is a user-authored prompt, not a tool result.
    """
    if entry.get("type") != "user" or entry.get("isSidechain"):
        return False
    message = entry.get("message")
    if not isinstance(message, dict):
        return False
    content = message.get("content")
    if isinstance(content, str):
        return True
    if isinstance(content, list):
        return not any(isinstance(block, dict) and block.get("type") == "tool_result" for block in content)
    return False


def _latest_usage(transcript_path: str, *, main_thread_only: bool) -> dict[str, Any] | None:
    """Scan a transcript file and return its last qualifying assistant usage.

    Args:
        transcript_path: Path to the transcript JSONL file.
        main_thread_only: Whether to skip sidechain assistant entries.

    Returns:
        The last qualifying usage dict, or None if the file is unreadable or
        contains no qualifying assistant message with usage data.
    """
    latest_usage: dict[str, Any] | None = None
    try:
        with Path(transcript_path).open(encoding="utf-8") as handle:
            for line in handle:
                usage = _usage_from_line(line, main_thread_only=main_thread_only)
                if usage is not None:
                    latest_usage = usage
    except OSError:
        return None
    return latest_usage


def _usage_from_line(line: str, *, main_thread_only: bool) -> dict[str, Any] | None:
    """Extract usage data from a transcript line if it is a qualifying assistant message.

    Args:
        line: A single JSONL line from the transcript.
        main_thread_only: Whether to skip a sidechain assistant entry.

    Returns:
        The usage dict, or None if the line is not a qualifying assistant message.
    """
    try:
        entry = json.loads(line)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(entry, dict) or entry.get("type") != "assistant":
        return None
    if main_thread_only and entry.get("isSidechain"):
        return None
    message = entry.get("message")
    if not isinstance(message, dict):
        return None
    usage = message.get("usage")
    if not isinstance(usage, dict):
        return None
    return _main_thread_usage(usage)


def _main_thread_usage(usage: dict[str, Any]) -> dict[str, Any]:
    """Return the true main-thread usage, unwrapping a server-tool roll-up."""
    iterations = usage.get("iterations")
    if isinstance(iterations, list):
        messages = [it for it in iterations if isinstance(it, dict) and it.get("type") == "message"]
        if messages:
            return messages[-1]
    return usage
