from __future__ import annotations

import contextlib
import json
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

import git
import pytest

from cline_hooks.core.outcome import Disposition, Outcome
from cline_hooks.core.plugin import HookResult, HooksPlugin, hookimpl
from cline_hooks.core.protocol import RawPayload, set_protocol
from cline_hooks.core.response import emit
from cline_hooks.core.vocabulary import CanonicalHook, PluginScope
from cline_hooks.frontends.claude_code.protocol import ClaudeCodeProtocol
from cline_hooks.frontends.opencode import OpencodeProtocol
from cline_hooks.frontends.pi import PiProtocol
from cline_hooks.handlers.commands import CommandRule
from cline_hooks.handlers.post_tool_use import handle_post_tool_use
from cline_hooks.handlers.pre_tool_use import handle_pre_tool_use
from cline_hooks.plugins.build_redirect import BuildRedirectPlugin
from cline_hooks.plugins.build_tools import BuildToolsSpec
from cline_hooks.plugins.command_rules import CommandRulesPlugin
from cline_hooks.plugins.managed_files import _is_managed_path
from cline_hooks.plugins.tool_guards import ToolGuardsPlugin, _starts_with_emoji
from cline_hooks.state.skills import record_skill
from cline_hooks.state.store import TaskStateStore
from tests.conftest import UNSUPPORTED_SYNTAX, CanonicalProtocol

if TYPE_CHECKING:
    from collections.abc import Callable
    import logging
    from pathlib import Path

    from pytest_mock import MockerFixture

    from cline_hooks.core.models import HookInput, HookInputPostToolUse, HookInputPreToolUse


def parse_data(raw: str) -> HookInput:
    return CanonicalProtocol().parse(RawPayload.from_stdin(raw))


_BASE = {
    "clineVersion": "1.0.0",
    "timestamp": "0",
    "taskId": "task-1",
    "userId": "user-1",
    "workspaceRoots": [],
    "hookName": "PreToolUse",
}


def _make_hook(
    tool_name: str,
    parameters: dict[str, object],
    workspace_roots: list[str] | None = None,
) -> HookInputPreToolUse:
    return cast(
        "HookInputPreToolUse",
        parse_data(
            json.dumps({
                **_BASE,
                "workspaceRoots": workspace_roots if workspace_roots is not None else [],
                "preToolUse": {"toolName": tool_name, "parameters": parameters},
            })
        ),
    )


def _run_pi(tool_name: str, tool_input: dict[str, object], parent_tool_call_id: str | None = None) -> str | None:
    payload = {
        "hook_event_name": "tool_call",
        "session_id": "t",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "parent_tool_call_id": parent_tool_call_id,
    }
    set_protocol(PiProtocol())
    hook = PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))
    outcome = handle_pre_tool_use(cast("HookInputPreToolUse", hook))
    return outcome.message if outcome.disposition is Disposition.BLOCK else None


def _run(
    tool_name: str,
    parameters: dict[str, object],
    workspace_roots: list[str] | None = None,
) -> dict[str, object] | None:
    hook = _make_hook(tool_name, parameters, workspace_roots)
    output: list[str] = []
    try:
        with patch("builtins.print", side_effect=lambda s, **kw: output.append(s)):
            outcome = handle_pre_tool_use(hook)
            if outcome is not None and outcome.message is not None:
                emit(outcome)
    except SystemExit:
        pass
    if not output:
        return None
    return cast("dict[str, object]", json.loads(output[0]))


def _init_clean_repo(path: Path) -> None:
    """Init a git repo at path with one committed file, leaving the tree clean."""
    repo = git.Repo.init(path)
    (path / "committed.txt").write_text("content")
    repo.index.add(["committed.txt"])
    author = git.Actor("Test", "test@example.com")
    repo.index.commit("initial", author=author, committer=author)


class TestStartsWithEmoji:
    @pytest.mark.parametrize(
        "text",
        [
            "👋 hello",
            "🎯 plan",
            "  🔧 with leading space",
            "\t🐍 tab prefix",
        ],
    )
    def test_returns_true_for_emoji_start(self, text: str) -> None:
        assert _starts_with_emoji(text) is True

    @pytest.mark.parametrize(
        "text",
        [
            "Hello",
            "no emoji here",
            "  plain text",
            "",
            "   ",
        ],
    )
    def test_returns_false_for_ascii_start(self, text: str) -> None:
        assert _starts_with_emoji(text) is False


class TestGrepBlock:
    def test_grep_standalone_is_not_blocked(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        result = _run("execute_command", {"command": "grep -r foo ."})
        assert result is None

    def test_grep_piped_to_non_build_is_not_blocked(self) -> None:
        result = _run("execute_command", {"command": "ps aux | grep python"})
        assert result is None

    def test_grep_without_build_not_blocked(self) -> None:
        result = _run("execute_command", {"command": "cat file.txt | grep foo"})
        assert result is None

    def test_non_grep_command_is_not_blocked(self) -> None:
        result = _run("execute_command", {"command": "ls -la"})
        assert result is None


class TestHeadTailBlock:
    def test_head_standalone_is_blocked(self) -> None:
        result = _run("execute_command", {"command": "head -n 10 file.txt"})
        assert result is not None
        assert "sed -n" in cast("str", result.get("errorMessage", ""))

    def test_head_piped_to_non_build_not_blocked(self) -> None:
        result = _run("execute_command", {"command": "ls | head"})
        assert result is None

    def test_tail_standalone_is_blocked(self) -> None:
        result = _run("execute_command", {"command": "tail -n 20 file.log"})
        assert result is not None
        assert "sed -n" in cast("str", result.get("errorMessage", ""))

    def test_tail_follow_without_build_not_blocked(self) -> None:
        result = _run("execute_command", {"command": "tail -f service.log"})
        assert result is None

    def test_tail_follow_uppercase_not_blocked(self) -> None:
        result = _run("execute_command", {"command": "tail -F service.log"})
        assert result is None

    def test_tail_combined_follow_flag_not_blocked(self) -> None:
        result = _run("execute_command", {"command": "tail -100f service.log"})
        assert result is None


class TestBuildOutputFilterScope:
    @pytest.mark.parametrize(
        "command",
        [
            "just build; printf x | tail",
            "just --help | head",
            "just --version | head",
            "just build && grep x package.json",
            "just build > build.log; grep build.log unrelated.txt",
            "just build | grep x package.json",
        ],
    )
    def test_filter_not_reading_build_output_is_not_blocked(self, command: str) -> None:
        result = _run("execute_command", {"command": command})
        assert result is None

    @pytest.mark.parametrize(
        ("command", "filter_name"),
        [
            ("just build > build.log; tail build.log", "tail"),
            ("just build > build.log; grep x < build.log", "grep"),
            ("just > build.log; grep x ./build.log", "grep"),
            ("just > build.log; grep -eFAIL build.log", "grep"),
        ],
    )
    def test_filter_reading_redirected_build_log_is_blocked(self, command: str, filter_name: str) -> None:
        result = _run("execute_command", {"command": command})
        assert result is not None
        read_instead = "`sed -n p <file>`"
        expected = f"MUST NOT filter build output with {filter_name} - MUST read the whole log with {read_instead}."
        assert result.get("errorMessage") == expected


class TestCatBlock:
    def test_standalone_cat_is_blocked(self) -> None:
        result = _run("execute_command", {"command": "cat /path/to/file.py"})
        assert result is not None
        assert "sed -n" in cast("str", result.get("errorMessage", ""))

    def test_cat_piped_to_other_command_is_allowed(self) -> None:
        result = _run("execute_command", {"command": "cat file.json | python3 -c 'import json'"})
        assert result is None

    def test_cat_piped_to_grep_is_allowed(self) -> None:
        result = _run("execute_command", {"command": "cat file.txt | grep foo"})
        assert result is None


class TestCommandRules:
    def test_rm_f_blocked(self) -> None:
        result = _run("execute_command", {"command": "rm -f file.txt"})
        assert result is not None
        assert "rm -f" in cast("str", result.get("errorMessage", "")).lower()

    def test_safe_command_allowed(self) -> None:
        result = _run("execute_command", {"command": "ls -la"})
        assert result is None


class TestUnsupportedShellSyntax:
    @pytest.mark.parametrize("command", UNSUPPORTED_SYNTAX)
    def test_command_bashlex_cannot_parse_is_allowed(self, command: str) -> None:
        assert _run("execute_command", {"command": command}) is None

    def test_rule_is_checked_inside_a_command_bashlex_cannot_parse(self) -> None:
        result = _run("execute_command", {"command": "[[ -n x ]] && rm -f file.txt"})
        assert result is not None
        assert "rm -f" in cast("str", result.get("errorMessage", "")).lower()


class TestEchoTrueBlock:
    def test_standalone_true_is_blocked(self) -> None:
        result = _run("execute_command", {"command": "true"})
        assert result is not None
        assert "standalone" in cast("str", result.get("errorMessage", "")).lower()

    def test_true_after_or_suppression_is_allowed(self) -> None:
        result = _run("execute_command", {"command": "some_cmd || true"})
        assert result is None

    def test_standalone_echo_is_blocked(self) -> None:
        result = _run("execute_command", {"command": "echo abc"})
        assert result is not None
        assert "standalone" in cast("str", result.get("errorMessage", "")).lower()

    def test_echo_piped_to_other_command_is_allowed(self) -> None:
        result = _run("execute_command", {"command": 'echo "x" | grep x'})
        assert result is None

    def test_echo_chained_with_other_command_is_allowed(self) -> None:
        result = _run("execute_command", {"command": 'echo "starting" && npm run build'})
        assert result is None

    @pytest.mark.parametrize("command", ["echo hi", "true"])
    def test_pi_nested_call_is_allowed(self, command: str) -> None:
        assert _run_pi("bash", {"command": command}, "codemode-call-1") is None

    def test_pi_top_level_true_is_blocked(self) -> None:
        result = _run_pi("bash", {"command": "true"})
        assert result is not None
        assert "standalone command" in result

    def test_echo_into_a_file_is_allowed(self) -> None:
        assert _run_pi("bash", {"command": "echo x > file"}) is None

    @pytest.mark.parametrize(
        "command", ["echo x >/dev/stderr", "echo x >/dev/stdout", "echo x 2>/dev/stderr", "echo x &>/dev/fd/2"]
    )
    def test_echo_to_a_terminal_stream_is_blocked(self, command: str) -> None:
        result = _run_pi("bash", {"command": command})
        assert result is not None
        assert "standalone echo" in result

    def test_pi_top_level_echo_is_blocked(self) -> None:
        result = _run_pi("bash", {"command": "echo done"})
        assert result is not None
        assert "standalone echo" in result


class TestPlanModeRespondEmojiCheck:
    def test_blocks_a_plan_without_emoji(self) -> None:
        assert _run("plan_mode_respond", {"plan": "No emoji"}) is not None

    def test_allows_a_plan_with_emoji(self) -> None:
        assert _run("plan_mode_respond", {"plan": "👋 Plan"}) is None

    def test_emoji_start_is_allowed(self) -> None:
        result = _run("plan_mode_respond", {"response": "👋 Hey there!"})
        assert result is None

    def test_ascii_start_is_blocked(self) -> None:
        result = _run("plan_mode_respond", {"response": "Hey there!"})
        assert result is not None
        assert "emoji" in cast("str", result.get("errorMessage", "")).lower()

    def test_empty_response_is_blocked(self) -> None:
        result = _run("plan_mode_respond", {"response": ""})
        assert result is not None

    def test_whitespace_only_response_is_blocked(self) -> None:
        result = _run("plan_mode_respond", {"response": "   "})
        assert result is not None

    def test_whitespace_then_emoji_is_allowed(self) -> None:
        result = _run("plan_mode_respond", {"response": "  🎯 with indent"})
        assert result is None

    def test_new_task_mentioned_in_block_message(self) -> None:
        result = _run("plan_mode_respond", {"response": "No emoji"})
        assert result is not None
        assert "new_task" in cast("str", result.get("errorMessage", ""))


class TestClearBlocksOnPass:
    def test_stale_block_cleared_after_successful_run(self) -> None:
        store = TaskStateStore()
        store.record_block("task-1", "execute_command", "some old reason")
        assert len(store.get_blocks("task-1")) == 1
        _run("execute_command", {"command": "ls -la"})
        assert store.get_blocks("task-1") == []

    def test_no_stale_blocks_when_no_previous_blocks(self) -> None:
        store = TaskStateStore()
        _run("execute_command", {"command": "ls -la"})
        assert store.get_blocks("task-1") == []

    def test_subagent_pass_does_not_clear_mains_blocks(self) -> None:
        store = TaskStateStore()
        store.record_block("task-1", "execute_command", "main's block")
        hook = cast(
            "HookInputPreToolUse",
            parse_data(
                json.dumps({
                    **_BASE,
                    "agentId": "agent-7",
                    "preToolUse": {"toolName": "execute_command", "parameters": {"command": "ls -la"}},
                })
            ),
        )
        with patch("builtins.print"), contextlib.suppress(SystemExit):
            handle_pre_tool_use(hook)
        assert len(store.get_blocks("task-1")) == 1

    def test_mains_pass_does_not_clear_a_running_subagents_blocks(self) -> None:
        store = TaskStateStore()
        store.record_block("task-1:agent-7", "execute_command", "subagent's block")
        _run("execute_command", {"command": "ls -la"})
        assert len(store.get_blocks("task-1:agent-7")) == 1

    def test_subagent_block_recorded_under_its_own_state_key(self) -> None:
        store = TaskStateStore()
        hook = cast(
            "HookInputPreToolUse",
            parse_data(
                json.dumps({
                    **_BASE,
                    "agentId": "agent-7",
                    "preToolUse": {"toolName": "execute_command", "parameters": {"command": "ls -la"}},
                })
            ),
        )
        with (
            patch(
                "cline_hooks.handlers.pre_tool_use.collect_hook_results",
                return_value=HookResult(block="blocked"),
            ),
            patch("builtins.print"),
            contextlib.suppress(SystemExit),
        ):
            handle_pre_tool_use(hook)
        assert len(store.get_blocks("task-1:agent-7")) == 1
        assert store.get_blocks("task-1") == []


class TestTeammateDelegationNudge:
    def _edit_output(self, transcript_entry: dict[str, object], tmp_path: Path, mocker: MockerFixture) -> list[str]:
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(json.dumps(transcript_entry) + "\n", encoding="utf-8")
        mocker.patch.dict("os.environ", {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"})
        set_protocol(ClaudeCodeProtocol())
        hook = _make_hook("replace_in_file", {"path": "/x.py"}).model_copy(update={"transcriptPath": str(transcript)})
        output: list[str] = []
        with patch("builtins.print", side_effect=lambda s, **kw: output.append(s)), contextlib.suppress(SystemExit):
            outcome = handle_pre_tool_use(hook)
            if outcome is not None and outcome.message is not None:
                emit(outcome)
        return output

    def test_teammate_gets_no_delegation_nudge(self, tmp_path: Path, mocker: MockerFixture) -> None:
        entry: dict[str, object] = {"type": "user", "teamName": "session-team01", "agentName": "probe"}
        assert self._edit_output(entry, tmp_path, mocker) == []

    def test_lead_gets_delegation_nudge(self, tmp_path: Path, mocker: MockerFixture) -> None:
        assert self._edit_output({"type": "user"}, tmp_path, mocker)


class TestForwardsAgentType:
    def _run_capturing_kwargs(self, agent_type: str) -> list[dict[str, object]]:
        captured: list[dict[str, object]] = []

        def _fake_collect(_plugins: object, _hook_name: str, **kwargs: object) -> object:
            captured.append(kwargs)
            from cline_hooks.core.plugin import HookResult

            return HookResult()

        hook = cast(
            "HookInputPreToolUse",
            parse_data(
                json.dumps({
                    **_BASE,
                    "agentType": agent_type,
                    "preToolUse": {
                        "toolName": "read_file",
                        "parameters": {"path": "/x.py"},
                    },
                })
            ),
        )
        with (
            patch(
                "cline_hooks.handlers.pre_tool_use.collect_hook_results",
                side_effect=_fake_collect,
            ),
            patch("builtins.print"),
            contextlib.suppress(SystemExit),
        ):
            handle_pre_tool_use(hook)
        return captured

    def test_agent_type_forwarded_to_plugins(self) -> None:
        captured = self._run_capturing_kwargs("Explore")
        assert captured
        assert all(kw.get("agent_type") == "Explore" for kw in captured)

    def test_empty_agent_type_forwarded(self) -> None:
        captured = self._run_capturing_kwargs("")
        assert captured
        assert all(kw.get("agent_type") == "" for kw in captured)


class TestInputUpdate:
    def test_a_plugins_input_update_reaches_the_outcome(self) -> None:
        result = HookResult(updated_input={"task": "new"}, fallback_notes=["hint"])
        with patch("cline_hooks.handlers.pre_tool_use.collect_hook_results", return_value=result):
            outcome = handle_pre_tool_use(_make_hook("read_file", {"path": "/x.py"}))
        assert outcome.updated_input == {"task": "new"}
        assert outcome.fallback_notes == ("hint",)


class TestGitPushMarkerBlock:
    def test_push_without_marker_is_allowed(self) -> None:
        record_skill("task-1", "git-usage")
        result = _run("execute_command", {"command": "git push"})
        assert result is None

    def test_push_via_absolute_git_path_without_marker_is_allowed(self) -> None:
        record_skill("task-1", "git-usage")
        result = _run("execute_command", {"command": "/usr/bin/git push"})
        assert result is None

    def test_marker_blocks_push(self, tmp_path: Path, mocker: MockerFixture) -> None:
        record_skill("task-1", "git-usage")
        (tmp_path / "some-marker").mkdir()
        repo_dir = tmp_path / "repo"
        repo_dir.mkdir()
        git.Repo.init(repo_dir)
        mocker.patch(
            "cline_hooks.handlers.push_guard.get_push_block_markers",
            return_value=("some-marker",),
        )
        result = _run("execute_command", {"command": "git push"}, workspace_roots=[str(repo_dir)])
        assert result is not None
        assert "managed workspace" in cast("str", result.get("errorMessage", ""))


class TestManagedFileWriteGuard:
    _MANAGED_FILE = "/Users/test/.claude/rules/managed-rule.md"

    @pytest.fixture(autouse=True)
    def _mock_managed_files(self) -> None:
        import cline_hooks.plugins.managed_files as module

        module._managed_files = {self._MANAGED_FILE}

    def test_is_managed_path_returns_true_for_managed_file(self) -> None:
        assert _is_managed_path(self._MANAGED_FILE) is True

    def test_is_managed_path_returns_false_for_unmanaged(self) -> None:
        assert _is_managed_path("/some/random/file.md") is False

    def test_is_managed_path_returns_false_for_unmanaged_in_same_dir(self) -> None:
        assert _is_managed_path("/Users/test/.claude/rules/my-custom-rule.md") is False

    def test_is_managed_path_handles_invalid_path(self) -> None:
        assert _is_managed_path("") is False

    def test_replace_in_file_blocked_for_managed_file(self) -> None:
        result = _run(
            "replace_in_file",
            {
                "path": self._MANAGED_FILE,
                "diff": "------- SEARCH\n=======\nnew\n+++++++ REPLACE",
            },
        )
        assert result is not None
        assert "source file" in cast("str", result.get("errorMessage", "")).lower()

    def test_replace_in_file_allowed_for_unmanaged_file(self) -> None:
        result = _run(
            "replace_in_file",
            {
                "path": "/Users/test/.claude/rules/my-custom-rule.md",
                "diff": "------- SEARCH\n=======\nnew\n+++++++ REPLACE",
            },
        )
        assert result is None or "source file" not in cast("str", result.get("errorMessage", "")).lower()

    def test_write_to_file_blocked_for_managed_file(self) -> None:
        result = _run(
            "write_to_file",
            {"path": self._MANAGED_FILE, "content": "# overwrite"},
        )
        assert result is not None
        assert "source file" in cast("str", result.get("errorMessage", "")).lower()

    def test_edit_blocked_message_names_resolved_source(self, mocker: MockerFixture) -> None:
        mocker.patch(
            "cline_hooks.plugins.managed_files._get_source_impl",
            return_value="/src/rules/managed-rule.md",
        )
        result = _run(
            "replace_in_file",
            {
                "path": self._MANAGED_FILE,
                "diff": "------- SEARCH\n=======\nnew\n+++++++ REPLACE",
            },
        )
        assert result is not None
        assert "/src/rules/managed-rule.md" in cast("str", result.get("errorMessage", ""))

    def test_edit_blocked_message_falls_back_when_source_unresolved(self, mocker: MockerFixture) -> None:
        mocker.patch("cline_hooks.plugins.managed_files._get_source_impl", return_value=None)
        result = _run(
            "replace_in_file",
            {
                "path": self._MANAGED_FILE,
                "diff": "------- SEARCH\n=======\nnew\n+++++++ REPLACE",
            },
        )
        assert result is not None
        assert cast("str", result.get("errorMessage", "")) == (
            f"{self._MANAGED_FILE} is managed by llm-prompts. MUST edit the source file "
            "instead, then run `llm-prompts update`."
        )

    def test_edit_blocked_message_falls_back_when_source_resolution_raises(self, mocker: MockerFixture) -> None:
        mocker.patch(
            "cline_hooks.plugins.managed_files._get_source_impl",
            side_effect=RuntimeError("boom"),
        )
        result = _run(
            "replace_in_file",
            {
                "path": self._MANAGED_FILE,
                "diff": "------- SEARCH\n=======\nnew\n+++++++ REPLACE",
            },
        )
        assert result is not None
        assert cast("str", result.get("errorMessage", "")) == (
            f"{self._MANAGED_FILE} is managed by llm-prompts. MUST edit the source file "
            "instead, then run `llm-prompts update`."
        )


class _NotePlugin(HooksPlugin):
    """Test double contributing a note to every hook, never a block."""

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        return HookResult(notes=["plugin note"])


class TestPluginNoteDoesNotSuppressToolCheck:
    def test_plan_mode_respond_check_still_fires(self, mocker: MockerFixture) -> None:
        mocker.patch(
            "cline_hooks.handlers.pre_tool_use.load_plugins",
            return_value=[_NotePlugin(), ToolGuardsPlugin()],
        )
        result = _run("plan_mode_respond", {"response": "No emoji"})
        assert result is not None
        assert "emoji" in cast("str", result.get("errorMessage", "")).lower()

    def test_command_rule_block_still_fires(self, mocker: MockerFixture) -> None:
        from cline_hooks.core.plugin import HookResult

        mocker.patch(
            "cline_hooks.handlers.pre_tool_use.collect_hook_results",
            return_value=HookResult(notes=["plugin note"]),
        )
        result = _run("execute_command", {"command": "rm -f x"})
        assert result is not None
        assert "rm -f" in cast("str", result.get("errorMessage", "")).lower()

    def test_plugin_note_still_reaches_context_modification(self, mocker: MockerFixture) -> None:
        from cline_hooks.core.plugin import HookResult

        mocker.patch(
            "cline_hooks.handlers.pre_tool_use.collect_hook_results",
            return_value=HookResult(notes=["plugin note"]),
        )
        result = _run("execute_command", {"command": "ls -la"})
        assert result is not None
        assert "plugin note" in cast("str", result.get("contextModification", ""))

    def test_plugin_note_accumulates_with_tool_note(self, mocker: MockerFixture) -> None:
        mocker.patch(
            "cline_hooks.handlers.pre_tool_use.load_plugins",
            return_value=[_NotePlugin(), ToolGuardsPlugin()],
        )
        result = _run(
            "replace_in_file",
            {
                "path": "/Users/test/.claude/rules/my-custom-rule.md",
                "diff": ("------- SEARCH\n=======\n# explains why we did this\n+++++++ REPLACE"),
            },
        )
        assert result is not None
        context = cast("str", result.get("contextModification", ""))
        assert "plugin note" in context
        assert "MUST NOT add a comment that refers to the change you are making" in context


class TestDelegationNudgeIntegration:
    def test_fires_for_write_to_file(self, mocker: MockerFixture) -> None:
        mocker.patch.dict("os.environ", {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"}, clear=True)
        result = _run("write_to_file", {"path": "/x.py", "content": "x"})
        assert result is not None
        assert "DELEGATION CHECK" in cast("str", result.get("contextModification", ""))

    def test_fires_for_mutating_shell_command(self, mocker: MockerFixture) -> None:
        mocker.patch.dict("os.environ", {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"}, clear=True)
        result = _run("execute_command", {"command": "npm run build"})
        assert result is not None
        assert "DELEGATION CHECK" in cast("str", result.get("contextModification", ""))


class TestLargeFileReadGuard:
    @pytest.mark.parametrize("params", [{}, {"start_line": 1}])
    def test_long_file_without_range_is_blocked(self, tmp_path: Path, params: dict[str, int]) -> None:
        file_path = tmp_path / "long.txt"
        file_path.write_text("\n" * 1001)
        result = _run("read_file", {"path": str(file_path), **params})
        assert result is not None
        error = cast("str", result.get("errorMessage", ""))
        assert "1001 lines" in error
        assert "MUST search it" in error

    def test_long_file_with_bounded_range_is_allowed(self, tmp_path: Path) -> None:
        file_path = tmp_path / "long.txt"
        file_path.write_text("\n" * 1001)
        result = _run("read_file", {"path": str(file_path), "start_line": 1, "end_line": 500})
        assert result is None

    def test_read_naming_only_a_start_line_counts_lines_from_there(self, tmp_path: Path) -> None:
        file_path = tmp_path / "long.txt"
        file_path.write_text("\n" * 1001)
        result = _run("read_file", {"path": str(file_path), "start_line": 500})
        assert result is None

    @pytest.mark.parametrize("params", [{}, {"start_line": 1, "end_line": 1001}])
    def test_read_of_an_unterminated_1001_line_file_is_blocked(self, tmp_path: Path, params: dict[str, int]) -> None:
        file_path = tmp_path / "long.txt"
        file_path.write_text("\n" * 1000 + "x")
        assert _run("read_file", {"path": str(file_path), **params}) is not None

    @pytest.mark.parametrize("name", ["image.png", "blob"])
    def test_long_binary_file_is_allowed(self, tmp_path: Path, name: str) -> None:
        file_path = tmp_path / name
        file_path.write_bytes(b"\x00" + b"\n" * 1001)
        result = _run("read_file", {"path": str(file_path)})
        assert result is None

    def test_short_file_without_range_is_allowed(self, tmp_path: Path) -> None:
        file_path = tmp_path / "short.txt"
        file_path.write_text("\n" * 10)
        result = _run("read_file", {"path": str(file_path)})
        assert result is None


class TestRequiredSkillGuardIntegration:
    @pytest.fixture(autouse=True)
    def outside_a_repo(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)

    def test_command_without_recorded_skill_is_blocked(self) -> None:
        result = _run("execute_command", {"command": "git commit -m x"})
        assert result is not None
        error = cast("str", result.get("errorMessage", ""))
        assert "git-usage" in error
        assert "skill" in error.lower()

    def test_command_with_recorded_skill_is_allowed(self) -> None:
        record_skill("task-1", "git-usage")
        result = _run("execute_command", {"command": "git commit -m x"})
        assert result is None

    @pytest.fixture
    def pi_git_skill(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        skill = tmp_path / "skills" / "git-usage" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("git skill text")
        monkeypatch.setenv("PI_CODING_AGENT_DIR", str(tmp_path))
        set_protocol(PiProtocol())

    def test_skill_text_reaches_the_retry_of_a_call_another_rule_blocked(self, pi_git_skill: None) -> None:
        blocked = handle_pre_tool_use(
            _make_hook("execute_command", {"command": 'git commit -m "first line\nsecond line"'})
        )
        assert blocked.disposition is Disposition.BLOCK
        assert "git skill text" not in "".join(blocked.skills.values())
        retry = handle_pre_tool_use(_make_hook("execute_command", {"command": "git commit -m x"}))
        assert retry.disposition is Disposition.ALLOW
        assert "git skill text" in "".join(retry.skills.values())
        assert "git skill text" in (retry.message or "")

    def test_skill_text_is_not_repeated_for_a_call_that_ran_and_failed(self, pi_git_skill: None) -> None:
        first = handle_pre_tool_use(_make_hook("execute_command", {"command": "git commit -m x"}))
        assert "git skill text" in "".join(first.skills.values())
        retry = handle_pre_tool_use(_make_hook("execute_command", {"command": "git commit -m x"}))
        assert "git skill text" not in "".join(retry.skills.values())


class TestAttemptCompletionTaskProgressGuard:
    def test_unchecked_items_block_with_count(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _init_clean_repo(tmp_path)
        monkeypatch.chdir(tmp_path)
        result = _run(
            "attempt_completion",
            {"task_progress": "- [ ] one\n- [x] two\n- [ ] three"},
        )
        assert result is not None
        error = cast("str", result.get("errorMessage", ""))
        assert "2 incomplete" in error

    def test_all_checked_items_is_allowed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _init_clean_repo(tmp_path)
        monkeypatch.chdir(tmp_path)
        result = _run("attempt_completion", {"task_progress": "- [x] one\n- [x] two"})
        assert result is None

    def test_empty_task_progress_is_allowed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _init_clean_repo(tmp_path)
        monkeypatch.chdir(tmp_path)
        result = _run("attempt_completion", {"task_progress": ""})
        assert result is None

    def test_absent_task_progress_is_allowed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _init_clean_repo(tmp_path)
        monkeypatch.chdir(tmp_path)
        result = _run("attempt_completion", {})
        assert result is None


class TestAttemptCompletionDirtyTreeGuard:
    def test_dirty_working_tree_blocks(self, tmp_path: Path) -> None:
        _init_clean_repo(tmp_path)
        (tmp_path / "committed.txt").write_text("modified")
        result = _run(
            "attempt_completion",
            {"task_progress": ""},
            workspace_roots=[str(tmp_path)],
        )
        assert result is not None
        assert "uncommitted changes" in cast("str", result.get("errorMessage", ""))

    def test_clean_working_tree_is_allowed(self, tmp_path: Path) -> None:
        _init_clean_repo(tmp_path)
        result = _run(
            "attempt_completion",
            {"task_progress": ""},
            workspace_roots=[str(tmp_path)],
        )
        assert result is None

    def test_non_repo_path_is_tolerated(self, tmp_path: Path) -> None:
        result = _run(
            "attempt_completion",
            {"task_progress": ""},
            workspace_roots=[str(tmp_path)],
        )
        assert result is None


@pytest.mark.parametrize(
    ("tool_name", "scopes"),
    [
        ("mcp__x__y", {CanonicalHook.PRE_TOOL_USE, PluginScope.PRE_MCP_TOOL_USE, PluginScope.TOOL_ALLOWED}),
        ("codemode", {CanonicalHook.PRE_TOOL_USE, PluginScope.TOOL_ALLOWED}),
        ("process", {CanonicalHook.PRE_TOOL_USE, PluginScope.TOOL_ALLOWED}),
    ],
)
def test_pi_tool_calls_reach_plugins_with_a_parent_id(tool_name: str, scopes: set[str], mocker: MockerFixture) -> None:
    collect = mocker.patch("cline_hooks.handlers.pre_tool_use.collect_hook_results", return_value=HookResult())
    payload = {"hook_event_name": "tool_call", "session_id": "t", "tool_name": tool_name, "parent_tool_call_id": "c1"}
    set_protocol(PiProtocol())
    handle_pre_tool_use(cast("HookInputPreToolUse", PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))))
    assert {call.args[1] for call in collect.call_args_list} == scopes
    assert all(call.kwargs["parent_tool_call_id"] == "c1" for call in collect.call_args_list)


class TestPreShellPluginScope:
    def test_reaches_plugin_with_documented_kwargs(self, mocker: MockerFixture) -> None:
        from cline_hooks.core.plugin import HooksPlugin
        from cline_hooks.core.vocabulary import PluginScope

        captured: list[dict[str, object]] = []

        class _CapturingPlugin(HooksPlugin):
            def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
                if hook_name == PluginScope.PRE_SHELL:
                    captured.append(kwargs)
                return None

        mocker.patch(
            "cline_hooks.handlers.pre_tool_use.load_plugins",
            return_value=[_CapturingPlugin()],
        )
        _run("execute_command", {"command": "ls -la"}, workspace_roots=["/repo"])
        assert len(captured) == 1
        kwargs = captured[0]
        assert kwargs["command"] == "ls -la"
        assert kwargs["workspace_roots"] == ["/repo"]
        assert kwargs["agent_type"] == ""

    def test_plugin_block_blocks_the_shell_call(self, mocker: MockerFixture) -> None:
        from cline_hooks.core.plugin import HookResult, HooksPlugin
        from cline_hooks.core.vocabulary import PluginScope

        class _BlockingPlugin(HooksPlugin):
            def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
                if hook_name == PluginScope.PRE_SHELL:
                    return HookResult(block="blocked by plugin")
                return None

        mocker.patch(
            "cline_hooks.handlers.pre_tool_use.load_plugins",
            return_value=[_BlockingPlugin()],
        )
        result = _run("execute_command", {"command": "ls -la"})
        assert result is not None
        assert "blocked by plugin" in cast("str", result.get("errorMessage", ""))


class TestRewritesFromDifferentScopes:
    def test_a_shell_rewrite_carries_the_earlier_generic_rewrite(self, mocker: MockerFixture) -> None:
        class _TimeoutPlugin(HooksPlugin):
            def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
                if hook_name == CanonicalHook.PRE_TOOL_USE:
                    return HookResult(updated_input={**cast("dict[str, object]", kwargs["parameters"]), "timeout": 900})
                return None

        class _CommandPlugin(HooksPlugin):
            def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
                if hook_name == PluginScope.PRE_SHELL:
                    parameters = cast("dict[str, object]", kwargs["parameters"])
                    return HookResult(updated_input={**parameters, "command": "ls -a"})
                return None

        mocker.patch(
            "cline_hooks.handlers.pre_tool_use.load_plugins", return_value=[_TimeoutPlugin(), _CommandPlugin()]
        )
        outcome = handle_pre_tool_use(_make_hook("execute_command", {"command": "ls"}))
        assert outcome.updated_input == {"command": "ls -a", "timeout": 900}


_RM_F_MESSAGE = "rm -f is not allowed. MUST drop -f (rm, or rm -r for a directory)."


class _FakeBuildPlugin(HooksPlugin):
    """Test double owning the build-command extension point and contributing `fakebuild`."""

    hookspecs = BuildToolsSpec

    @hookimpl
    def build_commands(self) -> frozenset[str]:
        return frozenset({"fakebuild"})


class _FakeToolRulePlugin(HooksPlugin):
    """Test double contributing a rule that blocks `faketool --danger`."""

    @hookimpl
    def command_rules(self) -> list[CommandRule]:
        return [
            CommandRule(
                command="faketool",
                blocked_flags=frozenset({"--danger"}),
                message="faketool --danger is not allowed.",
            )
        ]


class _PreShellBlockingPlugin(HooksPlugin):
    """Test double blocking every shell call."""

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        if hook_name == PluginScope.PRE_SHELL:
            return HookResult(block="blocked by plugin")
        return None


class _PreShellRecordingPlugin(HooksPlugin):
    """Test double recording every shell command it is shown."""

    def __init__(self) -> None:
        super().__init__()
        self.commands: list[object] = []

    def on_hook(self, hook_name: str, *, logger: logging.Logger, **kwargs: object) -> HookResult | None:
        if hook_name == PluginScope.PRE_SHELL:
            self.commands.append(kwargs["command"])
        return None


class TestCommandRuleEnforcement:
    def test_contributed_build_command_piped_into_tail_is_redirected(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(_FakeBuildPlugin(), BuildRedirectPlugin())
        set_protocol(PiProtocol())
        result = _run("execute_command", {"command": "fakebuild | tail -n 20"})
        assert result is not None
        assert "Full output" in str(result)

    def test_rule_message_wins_over_another_plugins_block(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(CommandRulesPlugin(), _PreShellBlockingPlugin())
        result = _run("execute_command", {"command": "rm -f x"})
        assert result is not None
        assert result.get("errorMessage") == _RM_F_MESSAGE

    def test_contributed_rule_is_enforced_alongside_standard_rules(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(CommandRulesPlugin(), _FakeToolRulePlugin())
        contributed = _run("execute_command", {"command": "faketool --danger"})
        standard = _run("execute_command", {"command": "rm -f x"})
        assert contributed is not None
        assert contributed.get("errorMessage") == "faketool --danger is not allowed."
        assert standard is not None
        assert standard.get("errorMessage") == _RM_F_MESSAGE

    def test_plugin_shell_guards_still_run_on_a_rule_blocked_command(self, use_plugins: Callable[..., None]) -> None:
        recorder = _PreShellRecordingPlugin()
        use_plugins(CommandRulesPlugin(), recorder)
        result = _run("execute_command", {"command": "rm -f x"})
        assert result is not None
        assert result.get("errorMessage") == _RM_F_MESSAGE
        assert recorder.commands == ["rm -f x"]


class TestOpencodeBufferedNotes:
    """Opencode holds a call's notes until the tool finishes, so a skill counts once the bridge reports them shown."""

    @pytest.fixture(autouse=True)
    def opencode_git_skill(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        skill = tmp_path / "skills" / "git-usage" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("git skill text")
        monkeypatch.setenv("OPENCODE_CONFIG_DIR", str(tmp_path))
        monkeypatch.chdir(tmp_path)
        set_protocol(OpencodeProtocol())

    @staticmethod
    def _pre(command: str) -> Outcome:
        payload = {
            "hook_event_name": "tool.execute.before",
            "session_id": "s",
            "tool_name": "shell",
            "tool_input": {"command": command},
        }
        raw = RawPayload.from_stdin(json.dumps(payload))
        return cast("Outcome", handle_pre_tool_use(cast("HookInputPreToolUse", OpencodeProtocol().parse(raw))))

    @staticmethod
    def _post(command: str, *, notes_delivered: bool, success: bool = True) -> None:
        payload = {
            "hook_event_name": "tool.execute.after",
            "session_id": "s",
            "tool_name": "shell",
            "tool_input": {"command": command},
            "tool_response": {"success": success, "result": ""},
            "notes_delivered": notes_delivered,
        }
        raw = RawPayload.from_stdin(json.dumps(payload))
        handle_post_tool_use(cast("HookInputPostToolUse", OpencodeProtocol().parse(raw)))

    def test_skill_text_comes_again_when_a_later_input_of_the_call_is_blocked(self) -> None:
        first = self._pre("git commit -m x")
        assert "git skill text" in "".join(first.skills.values())
        assert self._pre('git commit -m "first line\nsecond line"').disposition is Disposition.BLOCK
        assert "git skill text" in "".join(self._pre("git commit -m x").skills.values())

    def test_skill_text_comes_again_when_the_tool_failed_before_showing_it(self) -> None:
        assert "git skill text" in "".join(self._pre("git commit -m x").skills.values())
        self._post("git commit -m x", notes_delivered=False, success=False)
        assert "git skill text" in "".join(self._pre("git commit -m x").skills.values())

    @pytest.mark.parametrize("success", [True, False])
    def test_skill_text_is_not_repeated_once_the_notes_were_shown(self, success: bool) -> None:
        assert "git skill text" in "".join(self._pre("git commit -m x").skills.values())
        self._post("git commit -m x", notes_delivered=True, success=success)
        assert "git skill text" not in "".join(self._pre("git commit -m x").skills.values())


def test_pre_tool_use_plugins_get_the_raw_tool_name(mocker: MockerFixture) -> None:
    collect = mocker.patch("cline_hooks.handlers.pre_tool_use.collect_hook_results", return_value=HookResult())
    payload = {"hook_event_name": "tool_call", "session_id": "t", "tool_name": "fork_resume", "tool_input": {}}
    set_protocol(PiProtocol())
    handle_pre_tool_use(cast("HookInputPreToolUse", PiProtocol().parse(RawPayload.from_stdin(json.dumps(payload)))))
    pre = [call for call in collect.call_args_list if call.args[1] == CanonicalHook.PRE_TOOL_USE]
    assert [call.kwargs["raw_tool_name"] for call in pre] == ["fork_resume"]
