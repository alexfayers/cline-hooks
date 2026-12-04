from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import patch

import pytest

from cline_hooks.core.hook_kwargs import ToolFailedKwargs, TrackToolUseKwargs
from cline_hooks.core.models import HookInput, HookInputPostToolUse
from cline_hooks.core.plugin import HookResult, HooksPlugin, hookimpl
from cline_hooks.core.protocol import RawPayload, set_protocol
from cline_hooks.core.response import emit
from cline_hooks.core.vocabulary import CanonicalHook, PluginScope
from cline_hooks.frontends.claude_code import ClaudeCodeProtocol
from cline_hooks.frontends.kiro.protocol import KiroProtocol
from cline_hooks.frontends.pi import PiProtocol
from cline_hooks.handlers.post_tool_use import handle_post_tool_use
from cline_hooks.plugins.build_tools import BuildToolsPlugin
from cline_hooks.plugins.context_usage import context_note
from cline_hooks.plugins.nudges import _RETRO_THRESHOLD, NudgesPlugin, mark_edited
from cline_hooks.plugins.persistence import PersistencePlugin
from cline_hooks.plugins.plan_handoff import consume_plan_nudge, record_plan_exit
from cline_hooks.plugins.research import ResearchPlugin, get_research
from cline_hooks.plugins.tracking import TrackingPlugin
from cline_hooks.state.agents import agent_use_count, record_agent_start, record_agent_use
from cline_hooks.state.memory import (
    record_mcp_call,
    record_memory_write,
    reset as reset_memory,
)
from cline_hooks.state.retrospective import get_count, record_session
from cline_hooks.state.store import flush_counts, session_counts
from tests.conftest import CanonicalProtocol

if TYPE_CHECKING:
    from collections.abc import Callable
    import logging
    from pathlib import Path

    from tests.conftest import StubTranscript

    StubTranscriptT = Callable[..., StubTranscript]


def parse_data(raw: str) -> HookInput:
    return CanonicalProtocol().parse(RawPayload.from_stdin(raw))


_BASE = {
    "clineVersion": "1.0",
    "timestamp": "2024-01-01T00:00:00Z",
    "taskId": "task-1",
    "userId": "user-1",
    "workspaceRoots": ["/workspace"],
    "hookName": "PostToolUse",
}


def _make_hook(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
    tool_name: str,
    success: bool = True,
    result: str | None = None,
    parameters: dict[str, object] | None = None,
    workspace_roots: list[str] | None = None,
    transcript_path: str | None = None,
) -> HookInputPostToolUse:
    data = {
        **_BASE,
        "workspaceRoots": workspace_roots if workspace_roots is not None else ["/workspace"],
        "postToolUse": {
            "toolName": tool_name,
            "parameters": parameters or {},
            "success": success,
            "executionTimeMs": 10,
            "result": result,
        },
    }
    if transcript_path is not None:
        data["transcriptPath"] = transcript_path
    hook = parse_data(json.dumps(data))
    assert isinstance(hook, HookInputPostToolUse)
    return hook


@pytest.fixture(autouse=True)
def memory_up() -> None:
    record_mcp_call("task-1", "memory", "read_graph")


@pytest.fixture
def installed_tidy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Install `git-usage/tidy.md` under the active frontend's skills directory and return its path."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    set_protocol(KiroProtocol())
    part = tmp_path / "home" / ".kiro" / "skills" / "git-usage" / "tidy.md"
    part.parent.mkdir(parents=True)
    part.write_text("x")
    return part


def _run(hook: HookInputPostToolUse) -> dict[str, object] | None:
    output: list[str] = []
    try:
        with patch("builtins.print", side_effect=lambda s, **kw: output.append(s)):
            outcome = handle_post_tool_use(hook)
            if outcome is not None and outcome.message is not None:
                emit(outcome)
    except SystemExit:
        pass
    if not output:
        return None
    return cast("dict[str, object]", json.loads(output[0]))


class TestHandlePostToolUse:
    def test_failed_tool_fires_persist_reminder(self) -> None:
        hook = _make_hook("replace_in_file", success=False)
        result = _run(hook)
        assert result is not None
        context = str(result.get("contextModification", ""))
        assert "failed" in context.lower()
        assert "persist" in context.lower()

    def test_build_failed_triggers_alert(self) -> None:
        hook = _make_hook("execute_command", result="BUILD FAILED: went wrong", parameters={"command": "just"})
        result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "FAILED" in context

    def test_failed_build_tool_call_triggers_alert(self) -> None:
        hook = _make_hook("execute_command", success=False, result="BUILD FAILED: boom", parameters={"command": "just"})
        result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "It FAILED" in context

    def test_failure_note_names_the_tool_and_its_error(self) -> None:
        result = _run(_make_hook("bash", success=False, result="ls: cannot access 'x'\nmore detail"))
        context = str((result or {}).get("contextModification", ""))
        assert "Failed tool call `bash`: ls: cannot access 'x'" in context
        assert "next call" in context

    @pytest.mark.parametrize(
        "result",
        [
            "3 work calls ran inline since the last fork or checkpoint. Delegate this work to a fork, then retry.",
            "Error: WRONG SCOPE: You are writing to `x`. If intentional, run the exact same call again to proceed.",
            "Tool execution was blocked",
        ],
    )
    def test_no_failure_note_when_a_guard_stopped_the_call(self, result: str) -> None:
        context = str((_run(_make_hook("codemode", success=False, result=result)) or {}).get("contextModification", ""))
        assert "persist" not in context.lower()

    def test_failure_note_fires_when_only_later_output_mentions_a_guard(self) -> None:
        result = _run(_make_hook("bash", success=False, result="1 failed\nassert 'WRONG SCOPE' in text"))
        assert "persist" in str((result or {}).get("contextModification", "")).lower()

    def test_failed_tool_for_subagent_does_not_fire_persist_reminder(self) -> None:
        hook = _make_hook("replace_in_file", success=False)
        hook.agentId = "agent-7"
        result = _run(hook)
        context = str((result or {}).get("contextModification", ""))
        assert "persist" not in context.lower()


class TestPostToolUseContextNudge:
    def test_note_fires_on_tool_use(self, stub_transcript: StubTranscriptT) -> None:
        stub_transcript(tokens=310_000)
        hook = _make_hook("Read", transcript_path="session.jsonl")
        result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "CONTEXT STATUS" in context
        assert "310,000" in context

    def test_no_nudge_when_no_transcript_path(self) -> None:
        hook = _make_hook("Read")
        result = _run(hook)
        assert result is None

    def test_no_nudge_when_token_count_unavailable(self, stub_transcript: StubTranscriptT) -> None:
        stub_transcript(tokens=None)
        hook = _make_hook("Read", transcript_path="session.jsonl")
        result = _run(hook)
        assert result is None

    def test_band_already_claimed_by_user_prompt_submit_does_not_refire(self, stub_transcript: StubTranscriptT) -> None:
        stub_transcript(tokens=315_000)
        context_note("task-1", 310_000)
        hook = _make_hook("Read", transcript_path="session.jsonl")
        result = _run(hook)
        assert result is None


class TestPostToolUseContextWindow:
    def test_pi_usage_shows_tokens_window_and_percent(self) -> None:
        payload = {
            "hook_event_name": "tool_result",
            "session_id": "task-1",
            "cwd": "/workspace",
            "transcript_path": "session.jsonl",
            "tool_name": "read",
            "tool_input": {"path": "a.py"},
            "tool_response": {"success": True, "result": "x"},
            "context_window": 1_000_000,
            "context_tokens": 310_000,
        }
        hook = PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert isinstance(hook, HookInputPostToolUse)
        result = _run(hook)
        assert result is not None
        assert "310,000 / 500,000 tokens (62.0%)" in cast("str", result.get("contextModification", ""))


class TestPostToolUseContextNudgeSubagent:
    def test_subagent_crossing_tier_band_gets_subagent_wording(self, stub_transcript: StubTranscriptT) -> None:
        stub_transcript(subagent_tokens=310_000)
        hook = _make_hook("Read", transcript_path="session.jsonl")
        hook.agentId = "sub-1"
        result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "report your state to your caller/lead" in context
        assert "MUST ask the user" not in context

    def test_subagent_missing_transcript_produces_no_nudge(self, stub_transcript: StubTranscriptT) -> None:
        stub_transcript(subagent_tokens=None)
        hook = _make_hook("Read", transcript_path="session.jsonl")
        hook.agentId = "sub-1"
        result = _run(hook)
        context = cast("str", (result or {}).get("contextModification", ""))
        assert "CONTEXT STATUS" not in context

    def test_main_session_nudge_unchanged(self, stub_transcript: StubTranscriptT) -> None:
        stub_transcript(tokens=310_000)
        hook = _make_hook("Read", transcript_path="session.jsonl")
        result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "CONTEXT STATUS" in context
        assert "310,000" in context

    def test_subagent_band_scoped_separately_from_main(self, stub_transcript: StubTranscriptT) -> None:
        stub_transcript(tokens=310_000, subagent_tokens=310_000)
        subagent_hook = _make_hook("Read", transcript_path="session.jsonl")
        subagent_hook.agentId = "sub-1"
        _run(subagent_hook)
        main_hook = _make_hook("Read", transcript_path="session.jsonl")
        result = _run(main_hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "CONTEXT STATUS" in context
        assert "310,000" in context


class TestForwardsAgentType:
    def test_agent_type_forwarded_to_plugins(self) -> None:
        captured: list[dict[str, object]] = []

        def _fake_collect(_plugins: object, _hook_name: str, **kwargs: object) -> object:
            captured.append(kwargs)
            from cline_hooks.core.plugin import HookResult

            return HookResult()

        hook = _make_hook("read_file", parameters={"path": "/x.py"})
        hook.agentType = "Explore"
        with (
            patch(
                "cline_hooks.handlers.post_tool_use.collect_hook_results",
                side_effect=_fake_collect,
            ),
            patch("builtins.print"),
        ):
            handle_post_tool_use(hook)
        assert captured
        assert captured[0].get("agent_type") == "Explore"

    def test_subagent_task_id_is_the_per_agent_state_key(self) -> None:
        captured: list[dict[str, object]] = []

        def _fake_collect(_plugins: object, _hook_name: str, **kwargs: object) -> object:
            captured.append(kwargs)
            from cline_hooks.core.plugin import HookResult

            return HookResult()

        hook = _make_hook("read_file", parameters={"path": "/x.py"})
        hook.agentId = "agent-7"
        with (
            patch(
                "cline_hooks.handlers.post_tool_use.collect_hook_results",
                side_effect=_fake_collect,
            ),
            patch("builtins.print"),
        ):
            handle_post_tool_use(hook)
        assert captured
        assert all(kw.get("task_id") == "task-1:agent-7" for kw in captured)
        assert all(kw.get("agent_id") == "agent-7" for kw in captured)


class TestSkillDetectionViaRead:
    def test_skill_md_read_records_skill(self) -> None:
        hook = _make_hook(
            "read_file",
            parameters={"path": "/home/user/.kiro/skills/git-usage/SKILL.md"},
        )
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "git-usage")

    def test_skill_part_read_records_the_part(self, installed_tidy: Path) -> None:
        hook = _make_hook("read_file", parameters={"path": str(installed_tidy)})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "git-usage/tidy.md")

    def test_read_of_a_part_outside_the_installed_skills_does_not_record(
        self, installed_tidy: Path, tmp_path: Path
    ) -> None:
        decoy = tmp_path / "project" / "git-usage" / "tidy.md"
        decoy.parent.mkdir(parents=True)
        decoy.write_text("x")
        hook = _make_hook("read_file", parameters={"path": str(decoy)})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_not_called()

    def test_non_skill_read_does_not_record(self) -> None:
        hook = _make_hook("read_file", parameters={"path": "/home/user/project/README.md"})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_not_called()

    def test_skill_md_in_nested_path(self) -> None:
        hook = _make_hook(
            "read_file",
            parameters={"path": "/deep/nested/skills/pre-implementation/SKILL.md"},
        )
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "pre-implementation")

    def test_empty_path_does_not_record(self) -> None:
        hook = _make_hook("read_file", parameters={})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_not_called()

    def test_claude_code_read_skill_detected(self) -> None:
        hook = ClaudeCodeProtocol().parse(
            RawPayload.from_stdin(
                json.dumps({
                    "hook_event_name": "PostToolUse",
                    "session_id": "task-1",
                    "cwd": "/workspace",
                    "tool_name": "Read",
                    "tool_input": {"file_path": "/Users/me/.claude/skills/git-usage/SKILL.md"},
                })
            )
        )
        assert isinstance(hook, HookInputPostToolUse)
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "git-usage")


class TestSkillDetectionViaShellCommand:
    def test_cat_skill_md_records_skill(self) -> None:
        hook = _make_hook(
            "execute_command",
            parameters={"command": "cat /Users/me/.codex/skills/git-usage/SKILL.md"},
        )
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "git-usage")

    @pytest.mark.parametrize(
        "command",
        [
            "sed -n '1,200p' {part}",
            "cat < {part}",
            "cat ~/.kiro/skills/git-usage/tidy.md",
            'cat "$HOME/.kiro/skills/git-usage/tidy.md"',
            "cd {skills} && cat git-usage/tidy.md",
        ],
    )
    def test_shell_read_of_a_skill_part_records_the_part(self, command: str, installed_tidy: Path) -> None:
        command = command.format(part=installed_tidy, skills=installed_tidy.parent.parent)
        hook = _make_hook("execute_command", parameters={"command": command})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "git-usage/tidy.md")

    @pytest.mark.parametrize(
        "command",
        [
            "sed -n p -e q {part}",
            "sed -ne p {part}",
            "sed -f script.sed {part}",
            "awk -f script.awk {part}",
            "cat -e {part}",
        ],
    )
    def test_shell_read_of_a_skill_part_after_a_program_option_records_it(
        self, command: str, installed_tidy: Path
    ) -> None:
        hook = _make_hook("execute_command", parameters={"command": command.format(part=installed_tidy)})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "git-usage/tidy.md")

    @pytest.mark.parametrize(
        "command",
        [
            "sed 's#{part}#x#' notes.txt",
            "sed -n -e 's#{part}#x#' notes.txt",
            "sed -es#{part}#x# notes.txt",
            "awk -v x=1 '{{print \"{part}\"}}' notes.txt",
            "sed -n -e '# {skill}' notes.txt",
            "awk '# {skill}' notes.txt",
            "sed -n -f {part} notes.txt",
            "awk -f {part} notes.txt",
        ],
    )
    def test_skill_part_inside_a_sed_or_awk_program_does_not_record(self, command: str, installed_tidy: Path) -> None:
        formatted = command.format(part=installed_tidy, skill=installed_tidy.with_name("SKILL.md"))
        hook = _make_hook("execute_command", parameters={"command": formatted})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_not_called()

    @pytest.mark.parametrize("command", ["cat git-usage/tidy.md", "cat ./git-usage/tidy.md"])
    def test_shell_read_of_a_part_outside_the_installed_skills_does_not_record(
        self, command: str, installed_tidy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        decoy = tmp_path / "project" / "git-usage" / "tidy.md"
        decoy.parent.mkdir(parents=True)
        decoy.write_text("x")
        monkeypatch.chdir(tmp_path / "project")
        hook = _make_hook("execute_command", parameters={"command": command})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_not_called()

    @pytest.mark.parametrize(
        "command", ["echo /tmp/skills/git-usage/SKILL.md", "cat /tmp/skills/git-usage/SKILL.md.bak"]
    )
    def test_mentioning_or_backing_up_a_skill_file_does_not_record(self, command: str) -> None:
        hook = _make_hook("execute_command", parameters={"command": command})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_not_called()

    def test_sed_skill_md_records_skill(self) -> None:
        hook = _make_hook(
            "execute_command",
            parameters={"command": "sed -n '1,260p' /a/b/skills/pre-implementation/SKILL.md"},
        )
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "pre-implementation")

    def test_execute_command_skill_md_records_skill(self) -> None:
        hook = _make_hook(
            "execute_command",
            parameters={"command": "less /deep/skills/cr/SKILL.md"},
        )
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "cr")

    def test_git_command_does_not_record_skill(self) -> None:
        hook = _make_hook("Bash", parameters={"command": "git -P status --short"})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_not_called()

    def test_bare_skill_md_reference_does_not_record(self) -> None:
        hook = _make_hook("Bash", parameters={"command": "find . -name SKILL.md"})
        with patch("cline_hooks.plugins.tracking.record_skill") as mock_record:
            _run(hook)
        mock_record.assert_not_called()


class TestAgentUseRecording:
    def test_spawn_agent_records_use(self) -> None:
        hook = _make_hook("spawn_agent", parameters={"description": "research"})
        with patch("cline_hooks.plugins.tracking.record_agent_use") as mock_record:
            _run(hook)
        mock_record.assert_called_once_with("task-1", "spawn_agent", "")

    def test_spawn_agent_is_left_to_subagent_start_once_it_has_fired(self) -> None:
        record_agent_start("task-1", "agent-a")
        _run(_make_hook("spawn_agent", parameters={"description": "research"}))
        assert agent_use_count("task-1") == 1

    def test_spawn_agent_still_counts_after_an_earlier_tool_name_entry(self) -> None:
        record_agent_use("task-1", "Agent")
        _run(_make_hook("spawn_agent", parameters={"description": "research"}))
        assert agent_use_count("task-1") == 2

    def test_non_agent_tool_does_not_record(self) -> None:
        hook = _make_hook("execute_command", parameters={"command": "echo hi"})
        with patch("cline_hooks.plugins.tracking.record_agent_use") as mock_record:
            _run(hook)
        mock_record.assert_not_called()

    def test_agent_tool_does_not_record_skill_or_memory(self) -> None:
        hook = _make_hook("spawn_agent", parameters={"description": "research"})
        with (
            patch("cline_hooks.plugins.tracking.record_skill") as mock_skill,
            patch("cline_hooks.plugins.tracking.record_memory_write") as mock_memory,
        ):
            _run(hook)
        mock_skill.assert_not_called()
        mock_memory.assert_not_called()


class TestPlanExitRecording:
    def test_exit_plan_mode_records_plan_exit(self) -> None:
        _run(_make_hook("exit_plan_mode"))
        assert consume_plan_nudge("task-1") is True

    def test_non_plan_tool_does_not_record(self) -> None:
        _run(_make_hook("read_file", parameters={"path": "/x.py"}))
        assert consume_plan_nudge("task-1") is False

    def test_subagent_exit_plan_mode_does_not_record_plan_exit(self) -> None:
        hook = _make_hook("exit_plan_mode")
        hook.agentId = "sub-1"
        with patch("cline_hooks.plugins.plan_handoff.record_plan_exit") as mock_record:
            _run(hook)
        mock_record.assert_not_called()


class TestPlanHandoffNudgeFromPostToolUse:
    def test_plan_nudge_fires_after_plan_exit(self) -> None:
        record_plan_exit("task-1")
        result = _run(_make_hook("Read", parameters={"file_path": "/x.py"}))
        assert result is not None
        assert "PLAN COMPLETE" in cast("str", result.get("contextModification", ""))

    def test_nudge_does_not_self_consume_on_the_plan_exit_call(self) -> None:
        exit_result = _run(_make_hook("exit_plan_mode"))
        if exit_result is not None:
            assert "PLAN COMPLETE" not in cast("str", exit_result.get("contextModification", ""))

        next_result = _run(_make_hook("Read", parameters={"file_path": "/x.py"}))
        assert next_result is not None
        assert "PLAN COMPLETE" in cast("str", next_result.get("contextModification", ""))

        third_result = _run(_make_hook("Read", parameters={"file_path": "/y.py"}))
        if third_result is not None:
            assert "PLAN COMPLETE" not in cast("str", third_result.get("contextModification", ""))


class TestResearchRecording:
    def test_webfetch_records_url(self) -> None:
        _run(_make_hook("web_fetch", parameters={"url": "https://example.com/docs"}))
        assert get_research("task-1") == [{"tool": "web_fetch", "detail": "https://example.com/docs"}]

    def test_websearch_records_query(self) -> None:
        _run(_make_hook("web_search", parameters={"query": "python entry points"}))
        assert get_research("task-1") == [{"tool": "web_search", "detail": "python entry points"}]

    @pytest.mark.parametrize(
        ("tool_name", "arguments", "detail"),
        [
            ("web_search", {"query": "python entry points"}, "python entry points"),
            ("web_search", {"queries": ["pluggy", "pytest hooks"]}, "pluggy, pytest hooks"),
            ("fetch_content", {"url": "https://example.com/docs"}, "https://example.com/docs"),
            (
                "fetch_content",
                {"urls": ["https://a.example", "https://b.example"]},
                "https://a.example, https://b.example",
            ),
            ("source_check", {"claim": "pluggy is a plugin system", "queries": ["pluggy"]}, "pluggy"),
            ("source_check", {"claim": "pluggy is a plugin system"}, "pluggy is a plugin system"),
            ("get_search_content", {"responseId": "r1", "url": "https://example.com/docs"}, "https://example.com/docs"),
            ("get_search_content", {"responseId": "r1", "query": "pluggy"}, "pluggy"),
        ],
    )
    def test_pi_web_tools_record_their_query_or_urls(
        self, tool_name: str, arguments: dict[str, object], detail: str
    ) -> None:
        payload = {
            "hook_event_name": "tool_result",
            "session_id": "task-1",
            "cwd": "/workspace",
            "transcript_path": "session.jsonl",
            "tool_name": tool_name,
            "tool_input": arguments,
            "tool_response": {"success": True, "result": "x"},
        }
        hook = PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert isinstance(hook, HookInputPostToolUse)
        _run(hook)
        assert [record["detail"] for record in get_research("task-1")] == [detail]

    def test_non_research_tool_records_nothing(self) -> None:
        _run(_make_hook("read_file", parameters={"path": "/x.py"}))
        assert get_research("task-1") == []

    def test_failed_research_tool_records_nothing(self) -> None:
        _run(_make_hook("web_fetch", success=False, parameters={"url": "https://example.com"}))
        assert get_research("task-1") == []

    def test_subagent_records_under_its_own_state_key(self) -> None:
        hook = _make_hook("web_fetch", parameters={"url": "https://example.com/docs"})
        hook.agentId = "agent-7"
        hook.agentType = "Explore"
        _run(hook)
        assert get_research("task-1:agent-7") == [
            {"tool": "web_fetch", "detail": "https://example.com/docs", "agent": "Explore/agent-7"}
        ]
        assert get_research("task-1") == []


class TestClaudeCodeMcpResearchIntegration:
    def test_prefixed_mcp_tool_records_research_via_plugin(self, use_plugins: Callable[..., None]) -> None:
        """A Claude Code mcp__ name reaches the handler already normalised."""

        class _ReadInternalWebsitesPlugin(HooksPlugin):
            @hookimpl
            def research_tools(self) -> dict[str, Callable[[dict[str, Any]], str]]:
                return {"ReadInternalWebsites": lambda p: p.get("inputs", [""])[0]}

        payload = {
            "hook_event_name": "PostToolUse",
            "session_id": "task-1",
            "cwd": "/workspace",
            "tool_name": "mcp__builder-mcp__ReadInternalWebsites",
            "tool_input": {"inputs": ["https://example.com/x"]},
            "tool_response": {"success": True},
        }
        hook = ClaudeCodeProtocol().parse(RawPayload(raw=json.dumps(payload), data=payload, env={}))
        assert isinstance(hook, HookInputPostToolUse)
        assert hook.postToolUse is not None
        assert hook.postToolUse.toolName == "use_mcp_tool"

        use_plugins(ResearchPlugin(), _ReadInternalWebsitesPlugin())
        _run(hook)
        assert get_research("task-1") == [{"tool": "ReadInternalWebsites", "detail": "https://example.com/x"}]


class TestMemoryWarningOnSessionEnd:
    def test_warns_when_no_memory_writes(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        with patch("cline_hooks.plugins.nudges._get_diff_line_count", return_value=0):
            _run(_make_hook("replace_in_file"))
        hook = _make_hook("use_skill", parameters={"skill": "session-end"})
        result = _run(hook)
        assert result is not None
        context = str(result.get("contextModification", ""))
        assert "No memory writes" in context

    @pytest.mark.parametrize(
        "command",
        [
            "git apply fix.patch",
            "sed -i s/a/b/ f.py",
            "env MODE=x sed -i s/a/b/ f.py",
            "sed -ni 1,5p f.py",
            "sed -n --in-place 1p f.py",
            "sed -n 1,5w out.txt f.py",
            "sed -n 's/a/b/w out.txt' f.py",
            "sed -n -f script.sed f.py",
            "sed -n -e 1,5w out.txt f.py",
            "sed -n -e 1,5p -i f.py",
            "{ echo hi; } > f.py",
            "echo hi 2>err.txt",
            "git status 2>&1 > f.py",
            "echo $((1 + 2)) > f.py",
            "sed -n 1e f.py",
            "find . -name '*.tmp' -delete",
            "find . -exec rm {} +",
            "fd -x rm",
            "fd --exec=rm",
            "git diff --output=patch",
            "git log --output patch",
            "echo hi >f.py",
            "echo '>' > f.py",
        ],
    )
    def test_warns_after_shell_only_edit(self, use_plugins: Callable[..., None], command: str) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        _run(_make_hook("execute_command", parameters={"command": command}))
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" in str((result or {}).get("contextModification", ""))

    def test_warns_after_failed_shell_edit(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        _run(_make_hook("execute_command", success=False, parameters={"command": "sed -i s/a/b/ f.py; false"}))
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" in str((result or {}).get("contextModification", ""))

    def test_no_warning_without_main_agent_edits(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        _run(_make_hook("read_file"))
        _run(_make_hook("execute_command", parameters={"command": "git status"}))
        _run(_make_hook("execute_command", parameters={"command": "git -C . status"}))
        _run(_make_hook("execute_command", parameters={"command": "gh pr view 1"}))
        _run(_make_hook("execute_command", parameters={"command": "gh status"}))
        _run(_make_hook("execute_command", parameters={"command": "git remote -v"}))
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" not in str((result or {}).get("contextModification", ""))

    @pytest.mark.parametrize(
        "command",
        [
            "gh --repo owner/project pr view 1",
            "env -0",
            "env MODE=x",
            "env -u HOME ls",
            "sed -n 1,5p f.py",
            "sed -n '$p' f.py",
            "sed -n '/foo/p' f.py",
            "sed -n -e 1,5p f.py",
            "sed -ne 1,5p f.py",
            "git status 2>/dev/null",
            "git status 2>&1",
            "ls &>/dev/null",
            "git status # note >",
            "grep '>' f.py",
            'echo "a > b"',
        ],
    )
    def test_read_only_commands_are_not_edits(self, use_plugins: Callable[..., None], command: str) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        _run(_make_hook("execute_command", parameters={"command": command}))
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" not in str((result or {}).get("contextModification", ""))

    def test_malformed_command_is_not_an_edit(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        _run(_make_hook("execute_command", parameters={"command": 123}))
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" not in str((result or {}).get("contextModification", ""))

    @pytest.mark.parametrize("command", ["echo $((1 + 2))", "case x in a) echo hi;; esac"])
    def test_syntax_the_shell_parser_lacks_is_not_an_edit(self, use_plugins: Callable[..., None], command: str) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        _run(_make_hook("execute_command", parameters={"command": command}))
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" not in str((result or {}).get("contextModification", ""))

    def test_no_warning_in_subagent(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        mark_edited("task-1:sub-1")
        hook = _make_hook("use_skill", parameters={"skill": "session-end"})
        hook.agentId = "sub-1"
        result = _run(hook)
        assert "No memory writes" not in str((result or {}).get("contextModification", ""))

    def test_no_warning_when_memory_written(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        mark_edited("task-1")
        record_memory_write("task-1", "create_entities")
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" not in str((result or {}).get("contextModification", ""))

    def test_no_warning_for_non_session_end_skill(self) -> None:
        hook = _make_hook("use_skill", parameters={"skill": "git-usage"})
        result = _run(hook)
        if result is not None:
            context = str(result.get("contextModification", ""))
            assert "No memory writes" not in context


class TestMemoryReminderGate:
    @pytest.fixture(autouse=True)
    def memory_down(self) -> None:
        reset_memory("task-1")

    def test_no_session_end_warning_without_a_memory_server(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin())
        mark_edited("task-1")
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" not in str((result or {}).get("contextModification", ""))

    def test_session_end_warning_once_a_memory_call_succeeds(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin(), TrackingPlugin())
        mark_edited("task-1")
        _run(_make_hook("use_mcp_tool", parameters={"server_name": "memory", "tool_name": "read_graph"}))
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" in str((result or {}).get("contextModification", ""))

    def test_failed_memory_call_does_not_mark_memory_up(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(NudgesPlugin(), PersistencePlugin(), TrackingPlugin())
        mark_edited("task-1")
        _run(_make_hook("use_mcp_tool", success=False, parameters={"server_name": "memory", "tool_name": "x"}))
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert "No memory writes" not in str((result or {}).get("contextModification", ""))

    def test_no_failure_persist_note_without_a_memory_server(self) -> None:
        result = _run(_make_hook("replace_in_file", success=False))
        assert "persist" not in str((result or {}).get("contextModification", "")).lower()


class TestRetrospectiveCounter:
    def test_session_end_increments_counter(self) -> None:
        _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert get_count() == 1

    def test_handoff_increments_counter(self) -> None:
        _run(_make_hook("use_skill", parameters={"skill": "handoff"}))
        assert get_count() == 1

    def test_session_end_then_handoff_counts_once(self) -> None:
        _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        _run(_make_hook("use_skill", parameters={"skill": "handoff"}))
        assert get_count() == 1

    def test_non_wrap_up_skill_does_not_increment(self) -> None:
        _run(_make_hook("use_skill", parameters={"skill": "git-usage"}))
        assert get_count() == 0

    def test_reminder_fires_at_threshold(self) -> None:
        for i in range(_RETRO_THRESHOLD - 1):
            record_session(f"seed-{i}")
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert result is not None
        context = str(result.get("contextModification", ""))
        assert "sessions since your last /retrospective" in context

    def test_no_reminder_below_threshold(self) -> None:
        record_memory_write("task-1", "create_entities")
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        if result is not None:
            context = str(result.get("contextModification", ""))
            assert "since your last /retrospective" not in context

    def test_memory_warning_and_reminder_coexist(self) -> None:
        for i in range(_RETRO_THRESHOLD - 1):
            record_session(f"seed-{i}")
        mark_edited("task-1")
        result = _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert result is not None
        context = str(result.get("contextModification", ""))
        assert "No memory writes" in context
        assert "since your last /retrospective" in context


class TestSubagentExemptions:
    def test_commit_reminder_fires_for_main_session(self) -> None:
        hook = _make_hook("replace_in_file", parameters={"path": "/x.py"})
        with (
            patch("cline_hooks.handlers.post_tool_use.load_plugins", return_value=[NudgesPlugin()]),
            patch("cline_hooks.plugins.nudges._get_diff_line_count", return_value=500),
        ):
            result = _run(hook)
        assert result is not None
        assert "COMMIT REMINDER" in cast("str", result.get("contextModification", ""))

    def test_commit_reminder_skipped_for_subagent(self) -> None:
        hook = _make_hook("replace_in_file", parameters={"path": "/x.py"})
        hook.agentId = "sub-1"
        with (
            patch("cline_hooks.handlers.post_tool_use.load_plugins", return_value=[NudgesPlugin()]),
            patch("cline_hooks.plugins.nudges._get_diff_line_count", return_value=500),
        ):
            result = _run(hook)
        assert result is None or "COMMIT REMINDER" not in cast("str", result.get("contextModification", ""))

    def test_session_end_increments_counter_for_main_session(self) -> None:
        _run(_make_hook("use_skill", parameters={"skill": "session-end"}))
        assert get_count() == 1

    def test_session_end_does_not_increment_counter_for_subagent(self) -> None:
        hook = _make_hook("use_skill", parameters={"skill": "session-end"})
        hook.agentId = "sub-1"
        _run(hook)
        assert get_count() == 0


class _NotingPlugin(HooksPlugin):
    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        return HookResult(notes=["PLUGIN NOTE"])


class TestPluginNoteDoesNotTruncateLaterChecks:
    def test_plugin_note_does_not_suppress_build_failed_alert(self) -> None:
        hook = _make_hook("execute_command", result="BUILD FAILED: boom", parameters={"command": "just"})
        with patch(
            "cline_hooks.handlers.post_tool_use.load_plugins",
            return_value=[_NotingPlugin(), BuildToolsPlugin()],
        ):
            result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "PLUGIN NOTE" in context
        assert "It FAILED" in context

    def test_plugin_note_does_not_suppress_commit_reminder(self) -> None:
        hook = _make_hook("replace_in_file", parameters={"path": "/x.py"})
        with (
            patch(
                "cline_hooks.handlers.post_tool_use.load_plugins",
                return_value=[_NotingPlugin(), NudgesPlugin()],
            ),
            patch(
                "cline_hooks.plugins.nudges._get_diff_line_count",
                return_value=500,
            ),
        ):
            result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "PLUGIN NOTE" in context
        assert "COMMIT REMINDER" in context

    def test_plugin_note_does_not_suppress_memory_warning(self) -> None:
        mark_edited("task-1")
        hook = _make_hook("use_skill", parameters={"skill": "session-end"})
        with patch(
            "cline_hooks.handlers.post_tool_use.load_plugins",
            return_value=[_NotingPlugin(), PersistencePlugin()],
        ):
            result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "PLUGIN NOTE" in context
        assert "No memory writes" in context


class _CapturingPlugin(HooksPlugin):
    def __init__(self, scope: str, captured: list[dict[str, object]]) -> None:
        self._scope = scope
        self._captured = captured

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        if hook_name == self._scope:
            self._captured.append(kwargs)
        return None


class TestTrackToolUsePluginScope:
    def test_reaches_plugin_with_documented_kwargs(self, use_plugins: Callable[..., None]) -> None:
        captured: list[dict[str, object]] = []
        hook = _make_hook(
            "use_mcp_tool",
            parameters={"server_name": "s", "tool_name": "t", "arguments": {}},
        )
        use_plugins(_CapturingPlugin("TrackToolUse", captured))
        _run(hook)
        assert len(captured) == 1
        kwargs = captured[0]
        assert kwargs["task_id"] == "task-1"
        assert kwargs["tool_name"] == "use_mcp_tool"
        assert kwargs["mcp_tool_name"] == "t"
        assert kwargs["workspace_roots"] == ["/workspace"]
        assert kwargs["agent_type"] == ""

    def test_not_reached_on_tool_failure(self) -> None:
        captured: list[dict[str, object]] = []
        hook = _make_hook("execute_command", success=False)
        with patch(
            "cline_hooks.handlers.post_tool_use.load_plugins",
            return_value=[_CapturingPlugin("TrackToolUse", captured)],
        ):
            _run(hook)
        assert captured == []


class TestToolFailedPluginScope:
    def test_reaches_plugin_with_documented_kwargs(self) -> None:
        captured: list[dict[str, object]] = []
        hook = _make_hook("execute_command", success=False, parameters={"command": "boom"})
        with patch(
            "cline_hooks.handlers.post_tool_use.load_plugins",
            return_value=[_CapturingPlugin("ToolFailed", captured)],
        ):
            _run(hook)
        assert len(captured) == 1
        kwargs = captured[0]
        assert kwargs["task_id"] == "task-1"
        assert kwargs["tool_name"] == "execute_command"
        assert kwargs["parameters"] == {"command": "boom"}
        assert kwargs["workspace_roots"] == ["/workspace"]
        assert kwargs["agent_type"] == ""

    def test_plugin_note_merges_with_failure_reminder(self) -> None:
        class _FailureNotingPlugin(HooksPlugin):
            def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
                if hook_name == "ToolFailed":
                    return HookResult(notes=["FAILURE PLUGIN NOTE"])
                return None

        hook = _make_hook("execute_command", success=False)
        with patch(
            "cline_hooks.handlers.post_tool_use.load_plugins",
            return_value=[_FailureNotingPlugin(), PersistencePlugin()],
        ):
            result = _run(hook)
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "FAILURE PLUGIN NOTE" in context
        assert "persist" in context.lower()


class TestPostToolUseHandbackRescue:
    def test_withheld_agent_report_is_rescued_from_the_subagent_transcript(self, tmp_path: Path) -> None:
        set_protocol(ClaudeCodeProtocol())
        subagents_dir = tmp_path / "session" / "subagents"
        subagents_dir.mkdir(parents=True)
        handback = {
            "type": "assistant",
            "isSidechain": True,
            "message": {
                "role": "assistant",
                "content": [{"type": "tool_use", "name": "SubagentHandback", "input": {"message": "the report"}}],
            },
        }
        (subagents_dir / "agent-abc.jsonl").write_text(json.dumps(handback), encoding="utf-8")
        payload = {
            "hook_event_name": "PostToolUse",
            "session_id": "session-1",
            "cwd": "/workspace",
            "transcript_path": str(tmp_path / "session.jsonl"),
            "tool_name": "Agent",
            "tool_input": {},
            "tool_response": {
                "agentId": "abc",
                "content": [
                    {
                        "type": "text",
                        "text": "The subagent ended without delivering a report through SubagentHandback.",
                    }
                ],
            },
        }
        hook = ClaudeCodeProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert isinstance(hook, HookInputPostToolUse)
        result = _run(hook)
        assert result is not None
        context = cast("dict[str, str]", result["hookSpecificOutput"])["additionalContext"]
        assert "RESCUED SUBAGENT REPORT (handback withheld by harness, agentId=abc):\nthe report" in context

    def test_orphaned_handback_tells_the_subagent_to_stop_retrying(self) -> None:
        set_protocol(ClaudeCodeProtocol())
        payload = {
            "hook_event_name": "PostToolUse",
            "session_id": "session-1",
            "cwd": "/workspace",
            "agent_id": "abc",
            "agent_type": "worker",
            "tool_name": "SubagentHandback",
            "tool_input": {"message": "the report"},
            "tool_response": {
                "success": False,
                "message": "Nothing was sent: the agent that spawned you is no longer running.",
            },
        }
        hook = ClaudeCodeProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert isinstance(hook, HookInputPostToolUse)
        result = _run(hook)
        assert result is not None
        context = cast("dict[str, str]", result["hookSpecificOutput"])["additionalContext"]
        assert "HANDBACK UNDELIVERABLE" in context


class TestPiForkAgentCounts:
    @pytest.mark.parametrize(
        ("tool_name", "tool_input", "expected"),
        [
            ("fork", {"name": "secret-name", "task": "x"}, "fork:reader"),
            ("fork", {"name": "n", "task": "x", "role": "writer", "model": "sonnet"}, "fork:writer:cold"),
            ("fork", {"name": "n", "task": "x", "role": "team", "from": "base"}, "fork:team:from"),
            ("fork", {"name": "n", "task": "x", "role": "my-own-role"}, "fork:other"),
            ("fork", {"name": "n", "task": "x", "subagent_type": "secret"}, "fork:reader"),
            ("fork_resume", {"name": "n", "task": "x"}, "fork_resume:kept"),
            ("fork_resume", {"name": "n", "task": "x", "role": "writer"}, "fork_resume:writer"),
        ],
    )
    def test_counts_a_fixed_code_never_the_fork_name(
        self, use_plugins: Callable[..., None], tool_name: str, tool_input: dict[str, str], expected: str
    ) -> None:
        use_plugins(TrackingPlugin())
        payload = {
            "hook_event_name": "tool_result",
            "session_id": "task-1",
            "cwd": "/workspace",
            "tool_name": tool_name,
            "tool_input": tool_input,
            "tool_response": {"success": True, "result": "x"},
        }
        hook = PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert isinstance(hook, HookInputPostToolUse)
        _run(hook)
        flush_counts()
        assert session_counts(hook.stateKey)["agents"] == {expected: 1}


class TestPostToolUseChangedPaths:
    @staticmethod
    def _changed_paths(use_plugins: Callable[..., None], payload: dict[str, Any]) -> list[object]:
        received: list[object] = []

        class _Recorder(HooksPlugin):
            def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
                if hook_name in {CanonicalHook.POST_TOOL_USE, PluginScope.TOOL_FAILED}:
                    received.append(kwargs.get("changed_paths"))
                return None

        use_plugins(_Recorder())
        hook = PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert isinstance(hook, HookInputPostToolUse)
        _run(hook)
        return received

    @staticmethod
    def _pi_shell_payload(cwd: Path | str, command: str, **fields: object) -> dict[str, Any]:
        return {
            "hook_event_name": "tool_result",
            "session_id": "task-1",
            "cwd": str(cwd),
            "tool_name": "bash",
            "tool_input": {"command": command},
            "tool_response": {"success": True, "result": "x"},
            **fields,
        }

    @pytest.mark.parametrize(
        ("success", "scope", "kwargs_model"),
        [(True, PluginScope.TRACK_TOOL_USE, TrackToolUseKwargs), (False, PluginScope.TOOL_FAILED, ToolFailedKwargs)],
    )
    def test_typed_scope_kwargs_carry_the_changed_paths(
        self,
        use_plugins: Callable[..., None],
        success: bool,
        scope: str,
        kwargs_model: type[TrackToolUseKwargs | ToolFailedKwargs],
    ) -> None:
        received: list[list[str]] = []

        class _Recorder(HooksPlugin):
            def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
                if hook_name == scope:
                    received.append(kwargs_model.build(kwargs).changed_paths)
                return None

        use_plugins(_Recorder())
        payload = self._pi_shell_payload("/workspace", "ls", changed_paths=["/workspace/a.py"])
        payload["tool_response"]["success"] = success
        hook = PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert isinstance(hook, HookInputPostToolUse)
        _run(hook)
        assert received == [["/workspace/a.py"]]

    @pytest.mark.parametrize(
        ("tool", "success", "changed"), [("edit", True, True), ("write", True, True), ("edit", False, False)]
    )
    def test_a_file_edit_reports_its_path_once_it_succeeds(
        self, use_plugins: Callable[..., None], tool: str, success: bool, changed: bool
    ) -> None:
        payload = {
            **self._pi_shell_payload("/workspace", ""),
            "tool_name": tool,
            "tool_input": {"path": "src/a.py", "content": "x", "edits": [{"oldText": "a", "newText": "b"}]},
            "tool_response": {"success": success, "result": "x"},
        }
        assert self._changed_paths(use_plugins, payload) == [["/workspace/src/a.py"] if changed else []]

    def test_pi_changed_paths_parse_into_the_post_tool_use_fields(self) -> None:
        payload = self._pi_shell_payload("/workspace", "ls", changed_paths=["/workspace/a.py"])
        hook = PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert isinstance(hook, HookInputPostToolUse)
        assert hook.postToolUse is not None
        assert hook.postToolUse.changedPaths == ["/workspace/a.py"]

    def test_a_payload_without_changed_paths_has_no_changed_paths(self) -> None:
        hook = _make_hook("Read")
        assert hook.postToolUse is not None
        assert hook.postToolUse.changedPaths == []

    def test_plugins_receive_the_changed_paths(self, use_plugins: Callable[..., None]) -> None:
        payload = self._pi_shell_payload("/workspace", "ls", changed_paths=["/workspace/a.py"])
        assert self._changed_paths(use_plugins, payload) == [["/workspace/a.py"]]

    def test_a_skipped_snapshot_is_logged(self, caplog: pytest.LogCaptureFixture) -> None:
        payload = self._pi_shell_payload("/workspace", "ls", changed_paths_skipped="git status timed out")
        PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
        assert "git status timed out" in caplog.text

    def test_shell_write_targets_outside_git_are_changed_paths(
        self, use_plugins: Callable[..., None], tmp_path: Path
    ) -> None:
        command = "echo x > out.txt; mv a.txt moved.txt; cp b.txt sub/copied.txt; echo y | tee -a teed.txt"
        changed = self._changed_paths(use_plugins, self._pi_shell_payload(tmp_path, command, changed_paths=[]))
        expected = ["a.txt", "moved.txt", "out.txt", "sub/copied.txt", "teed.txt"]
        assert changed == [[str(tmp_path / name) for name in expected]]

    def test_shell_write_targets_join_the_paths_the_frontend_saw(
        self, use_plugins: Callable[..., None], tmp_path: Path
    ) -> None:
        payload = self._pi_shell_payload(tmp_path, "echo x > .env", changed_paths=[str(tmp_path / "other.txt")])
        assert self._changed_paths(use_plugins, payload) == [[str(tmp_path / ".env"), str(tmp_path / "other.txt")]]

    def test_a_failed_shell_call_reports_only_the_paths_the_frontend_saw(
        self, use_plugins: Callable[..., None], tmp_path: Path
    ) -> None:
        payload = self._pi_shell_payload(tmp_path, "echo x > .env", changed_paths=[])
        payload["tool_response"]["success"] = False
        assert self._changed_paths(use_plugins, payload) == [[]]

    def test_a_symlink_a_shell_call_made_is_reported_under_its_own_name(
        self, use_plugins: Callable[..., None], tmp_path: Path
    ) -> None:
        (tmp_path / "a.txt").write_text("x", encoding="utf-8")
        (tmp_path / "link.txt").symlink_to("a.txt")
        payload = self._pi_shell_payload(tmp_path, "ln -s a.txt link.txt", changed_paths=[])
        assert self._changed_paths(use_plugins, payload) == [[str(tmp_path / "link.txt")]]

    def test_shell_write_targets_in_another_repo_are_changed_paths(
        self, use_plugins: Callable[..., None], tmp_path: Path
    ) -> None:
        cwd, other = tmp_path / "cwd", tmp_path / "other"
        (other / ".git").mkdir(parents=True)
        command = f"sed -i s/a/b/ {other}/a.txt"
        payload = self._pi_shell_payload(cwd, command, changed_paths=[])
        assert self._changed_paths(use_plugins, payload) == [[str(other / "a.txt")]]

    def test_shell_removals_links_and_touches_are_changed_paths(
        self, use_plugins: Callable[..., None], tmp_path: Path
    ) -> None:
        command = (
            "rm -f gone.txt; touch -d yesterday new.txt; truncate -s 0 cut.txt; ln -sf a.txt link.txt;"
            " ln -s ../lib/shared.txt;"
            " install -m 644 a.txt b.txt bin; install -d made"
        )
        changed = self._changed_paths(use_plugins, self._pi_shell_payload(tmp_path, command, changed_paths=[]))
        expected = ["bin/a.txt", "bin/b.txt", "cut.txt", "gone.txt", "link.txt", "made", "new.txt", "shared.txt"]
        assert changed == [[str(tmp_path / name) for name in expected]]


def test_post_tool_use_plugins_get_the_raw_tool_name() -> None:
    payload = {"hook_event_name": "tool_result", "session_id": "t", "tool_name": "fork_resume", "tool_input": {}}
    set_protocol(PiProtocol())
    hook = cast("HookInputPostToolUse", PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload))))
    with (
        patch("cline_hooks.handlers.post_tool_use.collect_hook_results", return_value=HookResult()) as collect,
        patch("builtins.print"),
    ):
        handle_post_tool_use(hook)
    post = [call for call in collect.call_args_list if call.args[1] == CanonicalHook.POST_TOOL_USE]
    assert [call.kwargs["raw_tool_name"] for call in post] == ["fork_resume"]
