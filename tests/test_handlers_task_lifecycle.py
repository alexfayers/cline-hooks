from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

import git
import pytest

from cline_hooks.core.models import (
    HookInputSubagentStart,
    HookInputTaskCancel,
    HookInputTaskComplete,
    HookInputTaskResume,
    HookInputTaskStart,
    TaskStartFields,
)
from cline_hooks.core.plugin import HookResult, HooksPlugin, UserFacingNote
from cline_hooks.core.protocol import set_protocol
from cline_hooks.frontends.claude_code import ClaudeCodeProtocol
from cline_hooks.frontends.kiro import KiroProtocol
from cline_hooks.handlers.git_context import get_dirty_count
from cline_hooks.handlers.task_lifecycle import (
    _format_block_history,
    handle_subagent_start,
    handle_task_cancel,
    handle_task_complete,
    handle_task_resume,
    handle_task_start,
)
from cline_hooks.plugins.context_usage import should_nudge_context
from cline_hooks.plugins.ecosystem import EcosystemPlugin
from cline_hooks.plugins.nudges import increment
from cline_hooks.plugins.plan_handoff import consume_plan_nudge, record_plan_exit
from cline_hooks.state.agents import agent_use_count, has_agent_use, record_agent_use
from cline_hooks.state.finished import finished_keys, live_keys, mark_finished
from cline_hooks.state.memory import has_memory_writes, record_memory_write
from cline_hooks.state.skills import is_skill_called, record_skill
from cline_hooks.state.store import TaskBlockEvent, TaskStateStore
from cline_hooks.state.workspace import record_workspace, should_note_workspace_change
from tests.conftest import CanonicalProtocol

if TYPE_CHECKING:
    from collections.abc import Callable

BASE = {
    "clineVersion": "1.0",
    "timestamp": "2024-01-01T00:00:00Z",
    "taskId": "task-1",
    "userId": "user-1",
    "workspaceRoots": ["/workspace"],
    "model": None,
}


def _task_start(
    roots: list[str] | None = None, source: str = "", agent_type: str = "", agent_id: str | None = None
) -> HookInputTaskStart:
    return HookInputTaskStart(
        taskId="task-1",
        workspaceRoots=roots or ["/workspace"],
        hookName="TaskStart",
        taskStart=TaskStartFields(source=source),
        agentType=agent_type,
        agentId=agent_id,
    )


def _task_resume(roots: list[str] | None = None) -> HookInputTaskResume:
    return HookInputTaskResume(
        taskId="task-1",
        workspaceRoots=roots or ["/workspace"],
        hookName="TaskResume",
    )


def _task_cancel(roots: list[str] | None = None) -> HookInputTaskCancel:
    return HookInputTaskCancel(
        taskId="task-1",
        workspaceRoots=roots or ["/workspace"],
        hookName="TaskCancel",
    )


def _task_complete(roots: list[str] | None = None) -> HookInputTaskComplete:
    return HookInputTaskComplete(
        taskId="task-1",
        workspaceRoots=roots or ["/workspace"],
        hookName="TaskComplete",
    )


def _capture_output(hook_fn, hook_input):
    """Run a handler and capture its stdout JSON output."""
    captured: list[str] = []
    with patch("sys.stdout") as mock_stdout:
        mock_stdout.write = captured.append
        with pytest.raises(SystemExit):
            hook_fn(hook_input)
    return captured


class TestFormatBlockHistory:
    def test_includes_header(self) -> None:
        blocks = [TaskBlockEvent("tool", "reason", "2024-01-01T00:00:00Z")]
        result = _format_block_history(blocks)
        assert "previously interrupted" in result

    def test_includes_each_block(self) -> None:
        blocks = [
            TaskBlockEvent("tool-a", "reason A", "2024-01-01T00:00:00Z"),
            TaskBlockEvent("tool-b", "reason B", "2024-01-01T01:00:00Z"),
        ]
        result = _format_block_history(blocks)
        assert "tool-a" in result
        assert "reason B" in result


class TestGetDirtyCount:
    def test_counts_unstaged_and_untracked_files_but_not_staged_ones(self, tmp_path: Path) -> None:
        (tmp_path / "staged.txt").write_text("s")
        git.Repo.init(tmp_path).index.add(["staged.txt"])
        assert get_dirty_count([str(tmp_path)]) == 0

        (tmp_path / "staged.txt").write_text("changed")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "new.txt").write_text("n")

        assert get_dirty_count([str(tmp_path)]) == 2

    def test_returns_none_where_git_cannot_read_the_index(self, tmp_path: Path) -> None:
        git.Repo.init(tmp_path)
        (tmp_path / ".git" / "index").write_text("corrupt")
        assert get_dirty_count([str(tmp_path)]) is None

    def test_returns_none_for_invalid_repo(self, tmp_path: Path) -> None:
        assert get_dirty_count([str(tmp_path)]) is None

    def test_returns_none_for_empty_roots(self) -> None:
        assert get_dirty_count([]) is None


class _UserNotePlugin(HooksPlugin):
    def on_hook(self, hook_name: str, **kwargs: object) -> HookResult | None:
        if hook_name == "TaskStart":
            return HookResult(user_notes=[UserFacingNote(user_text="USER TEXT")])
        return None


class TestHandleTaskStart:
    def _run(self, hook: HookInputTaskStart) -> dict[str, object]:
        output: list[str] = []
        with (
            patch("builtins.print", side_effect=lambda s, **kw: output.append(s)),
            pytest.raises(SystemExit),
        ):
            handle_task_start(hook)
        return cast("dict[str, object]", json.loads(output[0]))

    def test_git_context_included_when_present(self, tmp_path: Path) -> None:
        with patch(
            "cline_hooks.plugins.session_context.get_git_context",
            return_value="Branch: main",
        ):
            result = self._run(_task_start([str(tmp_path)]))
        assert "Branch: main" in cast("str", result["contextModification"])

    def test_cancel_is_false(self, tmp_path: Path) -> None:
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            result = self._run(_task_start([str(tmp_path)]))
        assert result["cancel"] is False

    def test_agent_use_reset_on_start(self, tmp_path: Path) -> None:
        record_agent_use("task-1", "Agent")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)]))
        assert not has_agent_use("task-1")

    def test_per_agent_entries_reset_on_start(self, tmp_path: Path) -> None:
        record_agent_use("task-1:agent-a", "Agent")
        record_skill("task-1:agent-a", "git-usage")
        record_memory_write("task-1:agent-a", "create_entities")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)]))
        assert not has_agent_use("task-1:agent-a")
        assert not is_skill_called("task-1:agent-a", "git-usage")
        assert not has_memory_writes("task-1:agent-a")

    def test_finished_agents_reset_on_start(self, tmp_path: Path) -> None:
        mark_finished("task-1:agent-a")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)]))
        assert finished_keys("task-1") == set()

    def test_context_band_reset_on_start(self, tmp_path: Path) -> None:
        should_nudge_context("task-1", 210_000)
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)]))
        assert should_nudge_context("task-1", 210_000) is True

    def test_plan_exit_reset_on_start(self, tmp_path: Path) -> None:
        record_plan_exit("task-1")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)]))
        assert consume_plan_nudge("task-1") is False

    def test_skill_preserved_on_compact(self, tmp_path: Path) -> None:
        record_skill("task-1", "git-usage")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)], source="compact"))
        assert is_skill_called("task-1", "git-usage")

    def test_memory_writes_preserved_on_compact(self, tmp_path: Path) -> None:
        record_memory_write("task-1", "create_entities")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)], source="compact"))
        assert has_memory_writes("task-1")

    def test_agent_use_preserved_on_compact(self, tmp_path: Path) -> None:
        record_agent_use("task-1", "Agent")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)], source="compact"))
        assert has_agent_use("task-1")

    def test_context_band_reset_on_compact(self, tmp_path: Path) -> None:
        should_nudge_context("task-1", 210_000)
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)], source="compact"))
        assert should_nudge_context("task-1", 210_000) is True

    def test_turns_preserved_on_compact(self, tmp_path: Path) -> None:
        increment("task-1")
        increment("task-1")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)], source="compact"))
        assert increment("task-1") == 3

    def test_skill_preserved_on_resume(self, tmp_path: Path) -> None:
        record_skill("task-1", "git-usage")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)], source="resume"))
        assert is_skill_called("task-1", "git-usage")

    def test_skill_reset_on_startup(self, tmp_path: Path) -> None:
        record_skill("task-1", "git-usage")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)], source="startup"))
        assert not is_skill_called("task-1", "git-usage")

    def test_subagent_start_keeps_the_parent_skills(self, tmp_path: Path) -> None:
        record_skill("task-1", "git-usage")
        record_skill("task-1:agent-a", "cr")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_start([str(tmp_path)], source="startup", agent_type="writer", agent_id="agent-a"))
        assert is_skill_called("task-1", "git-usage")
        assert not is_skill_called("task-1:agent-a", "cr")

    def test_git_context_emitted_on_compact(self, tmp_path: Path) -> None:
        with patch(
            "cline_hooks.plugins.session_context.get_git_context",
            return_value="Branch: main",
        ):
            result = self._run(_task_start([str(tmp_path)], source="compact"))
        assert "Branch: main" in cast("str", result["contextModification"])

    def test_workspace_state_seeded_on_start(self, use_plugins: Callable[..., None], tmp_path: Path) -> None:
        use_plugins(EcosystemPlugin())
        self._run(_task_start([str(tmp_path)]))
        assert should_note_workspace_change("task-1", [str(tmp_path)]) is False
        assert should_note_workspace_change("task-1", ["/other"]) is True

    def test_plugins_receive_source_on_start(self, tmp_path: Path) -> None:
        captured: dict[str, object] = {}

        class _CapturingPlugin(HooksPlugin):
            def on_hook(self, hook_name: str, **kwargs: object) -> None:
                if hook_name == "TaskStart":
                    captured.update(kwargs)

        with (
            patch("cline_hooks.plugins.session_context.get_git_context", return_value=None),
            patch(
                "cline_hooks.handlers.task_lifecycle.load_plugins",
                return_value=[_CapturingPlugin()],
            ),
        ):
            self._run(_task_start([str(tmp_path)], source="compact"))
        assert captured.get("source") == "compact"

    def test_plugins_receive_agent_type_on_start(self, tmp_path: Path) -> None:
        captured: dict[str, object] = {}

        class _CapturingPlugin(HooksPlugin):
            def on_hook(self, hook_name: str, **kwargs: object) -> None:
                if hook_name == "TaskStart":
                    captured.update(kwargs)

        with (
            patch("cline_hooks.plugins.session_context.get_git_context", return_value=None),
            patch(
                "cline_hooks.handlers.task_lifecycle.load_plugins",
                return_value=[_CapturingPlugin()],
            ),
        ):
            self._run(_task_start([str(tmp_path)], agent_type="Explore"))
        assert captured.get("agent_type") == "Explore"

    def test_subagent_task_id_is_the_per_agent_state_key(self, tmp_path: Path) -> None:
        captured: dict[str, object] = {}

        class _CapturingPlugin(HooksPlugin):
            def on_hook(self, hook_name: str, **kwargs: object) -> None:
                if hook_name == "TaskStart":
                    captured.update(kwargs)

        hook = _task_start([str(tmp_path)])
        hook.agentId = "agent-7"
        with (
            patch("cline_hooks.plugins.session_context.get_git_context", return_value=None),
            patch(
                "cline_hooks.handlers.task_lifecycle.load_plugins",
                return_value=[_CapturingPlugin()],
            ),
        ):
            self._run(hook)
        assert captured.get("task_id") == "task-1:agent-7"
        assert captured.get("agent_id") == "agent-7"

    def _run_raw(self, hook: HookInputTaskStart) -> str:
        output: list[str] = []
        with (
            patch("builtins.print", side_effect=lambda s, **kw: output.append(s)),
            pytest.raises(SystemExit),
        ):
            handle_task_start(hook)
        return output[0] if output else ""

    def test_user_note_goes_to_system_message_on_claude_code(self, tmp_path: Path) -> None:
        set_protocol(ClaudeCodeProtocol("SessionStart"))
        try:
            with (
                patch(
                    "cline_hooks.plugins.session_context.get_git_context",
                    return_value=None,
                ),
                patch(
                    "cline_hooks.handlers.task_lifecycle.load_plugins",
                    return_value=[_UserNotePlugin()],
                ),
            ):
                raw = self._run_raw(_task_start([str(tmp_path)]))
        finally:
            set_protocol(CanonicalProtocol())
        payload = json.loads(raw)
        assert payload["systemMessage"] == "USER TEXT"

    def test_user_note_not_shown_to_model_without_user_channel(self, tmp_path: Path) -> None:
        set_protocol(KiroProtocol())
        try:
            with (
                patch(
                    "cline_hooks.plugins.session_context.get_git_context",
                    return_value=None,
                ),
                patch(
                    "cline_hooks.handlers.task_lifecycle.load_plugins",
                    return_value=[_UserNotePlugin()],
                ),
            ):
                raw = self._run_raw(_task_start([str(tmp_path)]))
        finally:
            set_protocol(CanonicalProtocol())
        assert "USER TEXT" not in raw
        assert "systemMessage" not in raw

    def test_plugin_problems_reach_the_model_and_the_user(self, tmp_path: Path) -> None:
        set_protocol(ClaudeCodeProtocol("SessionStart"))
        try:
            with (
                patch(
                    "cline_hooks.plugins.session_context.get_git_context",
                    return_value=None,
                ),
                patch(
                    "cline_hooks.handlers.task_lifecycle.get_plugin_problems",
                    return_value=["FakePlugin failed to load and is ignored"],
                ),
            ):
                raw = self._run_raw(_task_start([str(tmp_path)]))
        finally:
            set_protocol(CanonicalProtocol())
        payload = json.loads(raw)
        note = "cline-hooks plugin problems:\n- FakePlugin failed to load and is ignored"
        assert payload["systemMessage"] == note
        assert note in payload["hookSpecificOutput"]["additionalContext"]


class TestHandleTeammateStart:
    def test_teammate_is_live_under_its_lead_session(self, tmp_path: Path) -> None:
        team_dir = tmp_path / "teams" / "session-lead01"
        team_dir.mkdir(parents=True)
        (team_dir / "config.json").write_text(json.dumps({"leadSessionId": "lead-1"}), encoding="utf-8")
        transcript = tmp_path / "t.jsonl"
        entry = {"type": "user", "teamName": "session-lead01", "agentName": "probe"}
        transcript.write_text(json.dumps(entry) + "\n", encoding="utf-8")
        hook = HookInputSubagentStart(
            taskId="mate-1", workspaceRoots=["/workspace"], hookName="SubagentStart", transcriptPath=str(transcript)
        )
        set_protocol(ClaudeCodeProtocol("SubagentStart"))
        with (
            patch("cline_hooks.frontends.claude_code.transcript.home_dir", return_value=tmp_path),
            patch("builtins.print"),
            pytest.raises(SystemExit),
        ):
            handle_subagent_start(hook)
        assert live_keys("lead-1") == {"lead-1:mate-1"}


class TestHandleSubagentStart:
    @staticmethod
    def _start(agent_id: str) -> None:
        hook = HookInputSubagentStart(
            taskId="task-1", workspaceRoots=["/workspace"], hookName="SubagentStart", agentId=agent_id
        )
        with patch("builtins.print"), pytest.raises(SystemExit):
            handle_subagent_start(hook)

    def test_counts_each_agent_once_under_the_parent_session(self) -> None:
        for agent_id in ("agent-a", "agent-a", "agent-b"):
            self._start(agent_id)
        assert agent_use_count("task-1") == 2

    def test_restart_makes_a_finished_agent_live_again(self) -> None:
        mark_finished("task-1:agent-a")
        self._start("agent-a")
        assert live_keys("task-1") == {"task-1:agent-a"}
        assert finished_keys("task-1") == set()

    def test_a_start_without_an_agent_id_records_nothing(self) -> None:
        self._start("")
        assert not has_agent_use("task-1")


class TestHandleTaskResume:
    def _run(self, hook: HookInputTaskResume, store: TaskStateStore | None = None) -> dict[str, object]:
        output: list[str] = []
        with (
            patch("builtins.print", side_effect=lambda s, **kw: output.append(s)),
            patch(
                "cline_hooks.handlers.task_lifecycle._store",
                store or TaskStateStore(Path("/nonexistent")),
            ),
            pytest.raises(SystemExit),
        ):
            handle_task_resume(hook)
        return cast("dict[str, object]", json.loads(output[0]))

    def test_block_history_included_when_present(self, tmp_path: Path) -> None:
        store = TaskStateStore(tmp_path / "state.json")
        store.record_block("task-1", "tool", "reason")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            result = self._run(_task_resume([str(tmp_path)]), store=store)
        assert "interrupted" in cast("str", result["contextModification"])

    def test_no_block_history_when_none(self, tmp_path: Path) -> None:
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            result = self._run(_task_resume([str(tmp_path)]))
        assert "interrupted" not in cast("str", result["contextModification"])

    def test_skills_preserved_on_resume(self, tmp_path: Path) -> None:
        record_skill("task-1", "git-usage")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_resume([str(tmp_path)]))
        assert is_skill_called("task-1", "git-usage")

    def test_agent_use_preserved_on_resume(self, tmp_path: Path) -> None:
        record_agent_use("task-1", "Agent")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            self._run(_task_resume([str(tmp_path)]))
        assert has_agent_use("task-1")

    def test_workspace_state_seeded_on_resume(self, use_plugins: Callable[..., None], tmp_path: Path) -> None:
        use_plugins(EcosystemPlugin())
        self._run(_task_resume([str(tmp_path)]))
        assert should_note_workspace_change("task-1", [str(tmp_path)]) is False
        assert should_note_workspace_change("task-1", ["/other"]) is True

    def test_block_reason_naming_skill_re_nudges_that_skill(self, tmp_path: Path) -> None:
        store = TaskStateStore(tmp_path / "state.json")
        store.record_block(
            "task-1",
            "execute_command",
            "MUST use the `git-usage` skill before running this command",
        )
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            result = self._run(_task_resume([str(tmp_path)]), store=store)
        context = cast("str", result["contextModification"])
        assert "REQUIRED" in context
        assert "`git-usage`" in context

    def test_block_reason_naming_a_part_re_nudges_only_that_part(self, tmp_path: Path) -> None:
        store = TaskStateStore(tmp_path / "state.json")
        store.record_block(
            "task-1",
            "execute_command",
            "MUST use the `git-usage/tidy.md` skill part before running this command",
        )
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            result = self._run(_task_resume([str(tmp_path)]), store=store)
        context = cast("str", result["contextModification"])
        assert "`git-usage/tidy.md`" in context
        assert "`git-usage`" not in context

    def test_block_reason_without_skill_mention_is_not_re_nudged(self, tmp_path: Path) -> None:
        store = TaskStateStore(tmp_path / "state.json")
        store.record_block("task-1", "execute_command", "some unrelated block reason")
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            result = self._run(_task_resume([str(tmp_path)]), store=store)
        assert "REQUIRED" not in cast("str", result["contextModification"])

    def test_multiple_distinct_skills_are_listed_sorted_and_deduplicated(self, tmp_path: Path) -> None:
        store = TaskStateStore(tmp_path / "state.json")
        store.record_block(
            "task-1",
            "execute_command",
            "MUST use the `cr` skill before running this command",
        )
        store.record_block(
            "task-1",
            "execute_command",
            "MUST use the `git-usage` skill before running this command",
        )
        store.record_block(
            "task-1",
            "execute_command",
            "MUST use the `cr` skill before running this command",
        )
        with patch("cline_hooks.plugins.session_context.get_git_context", return_value=None):
            result = self._run(_task_resume([str(tmp_path)]), store=store)
        context = cast("str", result["contextModification"])
        assert "`cr`, `git-usage`" in context


class TestHandleTaskCancel:
    def _run(self, hook: HookInputTaskCancel, store: TaskStateStore | None = None) -> dict[str, object]:
        output: list[str] = []
        with (
            patch("builtins.print", side_effect=lambda s, **kw: output.append(s)),
            patch(
                "cline_hooks.handlers.task_lifecycle._store",
                store or TaskStateStore(Path("/nonexistent")),
            ),
            pytest.raises(SystemExit),
        ):
            handle_task_cancel(hook)
        return cast("dict[str, object]", json.loads(output[0]))

    def test_no_output_when_no_blocks(self, tmp_path: Path) -> None:
        result = self._run(_task_cancel([str(tmp_path)]))
        assert cast("str", result.get("contextModification", "")) == ""


class TestHandleTaskComplete:
    def _run(self, hook: HookInputTaskComplete, store: TaskStateStore | None = None) -> dict[str, object]:
        output: list[str] = []
        with (
            patch("builtins.print", side_effect=lambda s, **kw: output.append(s)),
            patch(
                "cline_hooks.handlers.task_lifecycle._store",
                store or TaskStateStore(Path("/nonexistent")),
            ),
            pytest.raises(SystemExit),
        ):
            handle_task_complete(hook)
        return cast("dict[str, object]", json.loads(output[0]))

    def test_clears_blocks_on_complete(self, tmp_path: Path) -> None:
        store = TaskStateStore(tmp_path / "state.json")
        store.record_block("task-1", "tool", "reason")
        self._run(_task_complete([str(tmp_path)]), store=store)
        assert store.get_blocks("task-1") == []

    def test_no_context_injected(self, tmp_path: Path) -> None:
        result = self._run(_task_complete([str(tmp_path)]))
        assert "contextModification" not in result

    def test_agent_use_reset_on_complete(self, tmp_path: Path) -> None:
        record_agent_use("task-1", "Agent")
        self._run(_task_complete([str(tmp_path)]))
        assert not has_agent_use("task-1")

    def test_finished_agents_reset_on_complete(self, tmp_path: Path) -> None:
        mark_finished("task-1:agent-a")
        self._run(_task_complete([str(tmp_path)]))
        assert finished_keys("task-1") == set()

    def test_context_band_reset_on_complete(self, tmp_path: Path) -> None:
        should_nudge_context("task-1", 210_000)
        self._run(_task_complete([str(tmp_path)]))
        assert should_nudge_context("task-1", 210_000) is True

    def test_plan_exit_reset_on_complete(self, tmp_path: Path) -> None:
        record_plan_exit("task-1")
        self._run(_task_complete([str(tmp_path)]))
        assert consume_plan_nudge("task-1") is False

    def test_workspace_state_reset_on_complete(self, tmp_path: Path) -> None:
        record_workspace("task-1", [str(tmp_path)])
        self._run(_task_complete([str(tmp_path)]))
        assert should_note_workspace_change("task-1", [str(tmp_path)]) is False
        assert should_note_workspace_change("task-1", ["/other"]) is True
