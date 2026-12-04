from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from cline_hooks.core.models import (
    HookInput,
    HookInputPostToolUse,
    HookInputPreToolUse,
    HookInputUserPromptSubmit,
)
from cline_hooks.core.protocol import Protocol, RawPayload
from cline_hooks.frontends.antigravity.protocol import AntigravityProtocol
from cline_hooks.frontends.claude_code.protocol import ClaudeCodeProtocol
from cline_hooks.frontends.codex.protocol import CodexProtocol
from cline_hooks.frontends.kiro.protocol import KiroProtocol
from cline_hooks.frontends.opencode.protocol import OpencodeProtocol
from cline_hooks.frontends.pi.protocol import PiProtocol

if TYPE_CHECKING:
    from collections.abc import Mapping

FIXTURES_DIR = Path(__file__).parent / "fixtures"

_CLAUDE_CODE_ENVELOPE: dict[str, Any] = {
    "taskId": "fixture-session-id",
    "workspaceRoots": ["/home/user/project"],
    "transcriptPath": "/home/user/.claude/projects/fixture/transcript.jsonl",
    "agentType": "",
    "agentId": None,
    "anchorId": None,
    "contextAnchors": None,
}
_KIRO_ENVELOPE: dict[str, Any] = {
    "taskId": "fixture-session-id",
    "workspaceRoots": ["/home/user/project"],
    "transcriptPath": "",
    "agentType": "",
    "agentId": None,
    "anchorId": None,
    "contextAnchors": None,
}
_ANTIGRAVITY_ENVELOPE: dict[str, Any] = {
    "taskId": "fixture-session-id",
    "workspaceRoots": ["/home/user/project"],
    "transcriptPath": (
        "/home/user/.gemini/antigravity/brain/fixture-session-id/.system_generated/logs/transcript.jsonl"
    ),
    "agentType": "gemini-3.6-flash-medium",
    "agentId": None,
    "anchorId": None,
    "contextAnchors": None,
}
_PI_ENVELOPE: dict[str, Any] = {
    "taskId": "fixture-session-id",
    "workspaceRoots": ["/home/user/project"],
    "transcriptPath": "/home/user/.pi/agent/sessions/fixture/session.jsonl",
    "agentType": "",
    "agentId": None,
    "anchorId": None,
    "contextAnchors": None,
}

_OPENCODE_ENVELOPE: dict[str, Any] = {
    "taskId": "fixture-session-id",
    "workspaceRoots": ["/home/user/project"],
    "transcriptPath": "",
    "agentType": "",
    "agentId": None,
    "anchorId": None,
    "contextAnchors": None,
}


def _fixture_path(frontend: str, name: str) -> Path:
    """Resolve a fixture path under the hook-type-first fixture layout.

    Args:
        frontend: The frontend's fixture file stem.
        name: A canonical hook name, or "tools/<ToolName>" for a per-tool PreToolUse fixture.

    Returns:
        The fixture file path.
    """
    if name.startswith("tools/"):
        tool = name.removeprefix("tools/")
        return FIXTURES_DIR / "PreToolUse" / "tools" / f"{frontend}_{tool}.json"
    return FIXTURES_DIR / name / f"{frontend}.json"


_WITHHELD_REPORT_TEXT = (
    "The subagent ended without delivering a report through SubagentHandback, "
    "so no report was delivered. Its unsent text is not shown."
)


def _agent_response(text: str) -> dict[str, Any]:
    return {"agentId": "agent-abc", "content": [{"type": "text", "text": text}]}


def _parse(
    frontend: str,
    name: str,
    protocol_cls: type[Protocol],
    env: Mapping[str, str] | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> HookInput:
    """Parse a fixture file through one frontend's protocol.

    Args:
        frontend: The frontend's fixture file stem.
        name: The fixture stem, optionally prefixed with "tools/".
        protocol_cls: The protocol whose parse() to exercise.
        env: Process environment the protocol may read for session id.
        overrides: Top-level payload keys to replace before parsing.

    Returns:
        The normalised HookInput.
    """
    data = json.loads(_fixture_path(frontend, name).read_text())
    if overrides:
        data = {**data, **overrides}
    raw = json.dumps(data)
    return protocol_cls().parse(RawPayload(raw=raw, data=data, env=env or {}))


class TestClaudeCodeNormalisation:
    def test_pre_tool_use(self) -> None:
        hook = _parse("claude-code", "PreToolUse", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
            },
        }

    def test_post_tool_use(self) -> None:
        hook = _parse("claude-code", "PostToolUse", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PostToolUse",
            "postToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
                "success": True,
                "executionTimeMs": 0,
                "result": "file1\nfile2",
                "changedPaths": [],
            },
        }

    def test_task_start(self) -> None:
        hook = _parse("claude-code", "TaskStart", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "TaskStart",
            "taskStart": {"task": "", "source": "startup"},
        }

    def test_user_prompt_submit(self) -> None:
        hook = _parse("claude-code", "UserPromptSubmit", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "UserPromptSubmit",
            "userPromptSubmit": {"userMessage": "Add a new test for the parser."},
        }

    def test_stop(self) -> None:
        hook = _parse("claude-code", "Stop", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "Stop",
            "stop": {"stopHookActive": False, "lastAssistantMessage": ""},
        }

    def test_tools_read(self) -> None:
        hook = _parse("claude-code", "tools/Read", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "read_file",
                "parameters": {"path": "/home/user/project/README.md", "start_line": 1, "end_line": 50},
            },
        }

    def test_tools_edit(self) -> None:
        hook = _parse("claude-code", "tools/Edit", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "replace_in_file",
                "parameters": {
                    "path": "/home/user/project/src/app.py",
                    "diff": "------- SEARCH\nold line\n=======\nnew line\n+++++++ REPLACE",
                },
            },
        }

    def test_tools_write(self) -> None:
        hook = _parse("claude-code", "tools/Write", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "write_to_file",
                "parameters": {
                    "path": "/home/user/project/notes.md",
                    "diff": "------- SEARCH\n=======\nhello\nworld\n+++++++ REPLACE",
                },
            },
        }

    def test_tools_notebook_edit(self) -> None:
        hook = _parse("claude-code", "tools/NotebookEdit", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "replace_in_file",
                "parameters": {
                    "path": "/home/user/project/analysis.ipynb",
                    "diff": "------- SEARCH\n=======\nprint('hi')\n+++++++ REPLACE",
                },
            },
        }

    def test_tools_multi_edit(self) -> None:
        hook = _parse("claude-code", "tools/MultiEdit", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "replace_in_file",
                "parameters": {
                    "path": "/home/user/project/src/app.py",
                    "diff": "------- SEARCH\nold one\n=======\nnew one\n+++++++ REPLACE\n"
                    "------- SEARCH\nold two\n=======\nnew two\n+++++++ REPLACE",
                },
            },
        }

    def test_subagent_stop(self) -> None:
        hook = _parse("claude-code", "SubagentStop", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "transcriptPath": "",
            "agentType": "general-purpose",
            "agentId": "fixture-agent-id",
            "hookName": "SubagentStop",
            "subagentStop": {"stopHookActive": False, "lastAssistantMessage": "Done."},
        }

    def test_tools_mcp(self) -> None:
        hook = _parse("claude-code", "tools/Mcp", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "use_mcp_tool",
                "parameters": {
                    "server_name": "memory",
                    "tool_name": "create_entities",
                    "arguments": json.dumps({"project": "demo", "entities": [{"name": "e1"}]}),
                },
            },
        }

    def test_tools_send_message(self) -> None:
        hook = _parse("claude-code", "tools/SendMessage", ClaudeCodeProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "send_message",
                "parameters": {"to": "peer", "message": "HANDOFF-ACK w1:p1\nUse the pickup skill."},
            },
        }


class TestKiroNormalisation:
    def test_pre_tool_use(self) -> None:
        hook = _parse("kiro", "PreToolUse", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
            },
        }

    def test_post_tool_use(self) -> None:
        hook = _parse("kiro", "PostToolUse", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "PostToolUse",
            "postToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
                "success": True,
                "executionTimeMs": 0,
                "result": "file1\nfile2",
                "changedPaths": [],
            },
        }

    def test_task_start(self) -> None:
        hook = _parse("kiro", "TaskStart", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "TaskStart",
            "taskStart": {"task": "", "source": "startup"},
        }

    def test_user_prompt_submit(self) -> None:
        hook = _parse("kiro", "UserPromptSubmit", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "UserPromptSubmit",
            "userPromptSubmit": {"userMessage": "Add a new test for the parser."},
        }

    def test_stop(self) -> None:
        hook = _parse("kiro", "Stop", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "Stop",
            "stop": {"stopHookActive": False, "lastAssistantMessage": "Done."},
        }

    def test_tools_shell(self) -> None:
        hook = _parse("kiro", "tools/Shell", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la", "summary": "list files"},
            },
        }

    def test_tools_read(self) -> None:
        hook = _parse("kiro", "tools/Read", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "read_file",
                "parameters": {"path": "/home/user/project/README.md"},
            },
        }

    def test_tools_grep(self) -> None:
        hook = _parse("kiro", "tools/Grep", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {"toolName": "read_file", "parameters": {}},
        }

    def test_tools_write(self) -> None:
        hook = _parse("kiro", "tools/Write", KiroProtocol)
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "replace_in_file",
                "parameters": {
                    "path": "/home/user/project/src/app.py",
                    "diff": "------- SEARCH\nold line\n=======\nnew line\n+++++++ REPLACE",
                },
            },
        }

    def test_stop_session_id_falls_back_to_kiro_env_var(self) -> None:
        hook = _parse(
            "kiro",
            "Stop",
            KiroProtocol,
            env={"KIRO_SESSION_ID": "kiro-env-session"},
            overrides={"session_id": ""},
        )
        assert hook.model_dump() == {
            **_KIRO_ENVELOPE,
            "taskId": "kiro-env-session",
            "hookName": "Stop",
            "stop": {"stopHookActive": False, "lastAssistantMessage": "Done."},
        }


class TestCodexNormalisation:
    @pytest.mark.parametrize(
        "name",
        [
            "PreToolUse",
            "PostToolUse",
            "TaskStart",
            "UserPromptSubmit",
            "Stop",
            "tools/Read",
            "tools/Edit",
            "tools/Write",
            "tools/Mcp",
            "tools/SendMessage",
        ],
    )
    def test_matches_claude_code_normalisation(self, name: str) -> None:
        assert (
            _parse("claude-code", name, CodexProtocol).model_dump()
            == _parse("claude-code", name, ClaudeCodeProtocol).model_dump()
        )

    def test_pre_tool_use_concrete_value(self) -> None:
        hook = _parse("claude-code", "PreToolUse", CodexProtocol)
        assert hook.model_dump() == {
            **_CLAUDE_CODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
            },
        }


class TestAntigravityNormalisation:
    def test_pre_tool_use(self) -> None:
        hook = _parse("antigravity", "PreToolUse", AntigravityProtocol)
        assert hook.model_dump() == {
            **_ANTIGRAVITY_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
            },
        }

    def test_post_tool_use(self) -> None:
        hook = _parse("antigravity", "PostToolUse", AntigravityProtocol)
        assert hook.model_dump() == {
            **_ANTIGRAVITY_ENVELOPE,
            "hookName": "PostToolUse",
            "postToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
                "success": True,
                "executionTimeMs": 0,
                "result": None,
                "changedPaths": [],
            },
        }

    def test_post_tool_use_error_becomes_a_failed_result(self) -> None:
        hook = _parse(
            "antigravity",
            "PostToolUse",
            AntigravityProtocol,
            overrides={"error": "exit status 1"},
        )
        assert hook.model_dump() == {
            **_ANTIGRAVITY_ENVELOPE,
            "hookName": "PostToolUse",
            "postToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
                "success": False,
                "executionTimeMs": 0,
                "result": "exit status 1",
                "changedPaths": [],
            },
        }

    def test_stop(self) -> None:
        hook = _parse("antigravity", "Stop", AntigravityProtocol)
        assert hook.model_dump() == {
            **_ANTIGRAVITY_ENVELOPE,
            "hookName": "Stop",
            "stop": {"stopHookActive": False, "lastAssistantMessage": ""},
        }

    def test_tools_read_carries_its_line_range(self) -> None:
        hook = _parse("antigravity", "tools/Read", AntigravityProtocol)
        assert hook.model_dump() == {
            **_ANTIGRAVITY_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "read_file",
                "parameters": {
                    "path": "/home/user/project/README.md",
                    "start_line": 1,
                    "end_line": 40,
                },
            },
        }

    def test_tools_write(self) -> None:
        hook = _parse("antigravity", "tools/Write", AntigravityProtocol)
        assert hook.model_dump() == {
            **_ANTIGRAVITY_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "write_to_file",
                "parameters": {
                    "path": "/home/user/project/notes.md",
                    "diff": "------- SEARCH\n=======\nhello\nworld\n+++++++ REPLACE",
                },
            },
        }

    def test_tools_edit(self) -> None:
        hook = _parse("antigravity", "tools/Edit", AntigravityProtocol)
        assert hook.model_dump() == {
            **_ANTIGRAVITY_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "replace_in_file",
                "parameters": {
                    "path": "/home/user/project/src/app.py",
                    "diff": "------- SEARCH\nold line\n=======\nnew line\n+++++++ REPLACE",
                },
            },
        }

    def test_tools_multi_edit_carries_each_chunk_as_a_diff_block(self) -> None:
        hook = _parse("antigravity", "tools/MultiEdit", AntigravityProtocol)
        assert hook.model_dump() == {
            **_ANTIGRAVITY_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "replace_in_file",
                "parameters": {
                    "path": "/home/user/project/src/app.py",
                    "diff": "------- SEARCH\nold one\n=======\nnew one\n+++++++ REPLACE\n"
                    "------- SEARCH\nold two\n=======\nnew two\n+++++++ REPLACE",
                },
            },
        }


class TestPiNormalisation:
    def test_pre_tool_use(self) -> None:
        hook = _parse("pi", "PreToolUse", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
            },
        }

    @pytest.mark.parametrize(
        ("session_name", "agent_type", "agent_id"),
        [
            ("Explore#1a2b3c4d", "Explore", "1a2b3c4d"),
            ("my#review#0f1e2d3c", "my#review", "0f1e2d3c"),
            ("", "", None),
            ("refactor auth", "", None),
            ("ticket#42", "", None),
        ],
    )
    def test_subagent_identity_comes_from_the_session_name(
        self, session_name: str, agent_type: str, agent_id: str | None
    ) -> None:
        hook = _parse("pi", "PreToolUse", PiProtocol, overrides={"session_name": session_name})
        assert (hook.agentType, hook.agentId) == (agent_type, agent_id)

    @pytest.mark.parametrize(
        ("overrides", "agent_type", "agent_id"),
        [
            ({"agent_type": "worker", "agent_id": "run-1", "session_name": ""}, "worker", "run-1"),
            ({"agent_type": "", "agent_id": ""}, "", ""),
            ({"agent_type": "worker", "agent_id": "run-1", "session_name": "Explore#1a2b3c4d"}, "Explore", "1a2b3c4d"),
        ],
    )
    def test_subagent_identity_comes_from_the_herdsman_fields(
        self, overrides: dict[str, str], agent_type: str, agent_id: str
    ) -> None:
        hook = _parse("pi", "PreToolUse", PiProtocol, overrides=overrides)
        assert (hook.agentType, hook.agentId) == (agent_type, agent_id)

    def test_the_context_anchors_come_from_the_bridge(self) -> None:
        overrides = {"anchor_id": "call-1", "context_anchors": ["e1", "call-1"]}
        hook = _parse("pi", "PreToolUse", PiProtocol, overrides=overrides)
        assert (hook.anchorId, hook.contextAnchors) == ("call-1", ["e1", "call-1"])

    @pytest.mark.parametrize("name", ["PostToolUse", "UserPromptSubmit"])
    def test_context_usage_comes_from_the_bridge(self, name: str) -> None:
        hook = _parse("pi", name, PiProtocol, overrides={"context_window": 1_000_000, "context_tokens": 210_000})
        assert isinstance(hook, HookInputPostToolUse | HookInputUserPromptSubmit)
        fields = hook.postToolUse if isinstance(hook, HookInputPostToolUse) else hook.userPromptSubmit
        assert fields is not None
        assert fields.frontend_kwargs().items() >= {"context_window": 1_000_000, "context_tokens": 210_000}.items()

    @pytest.mark.parametrize("name", ["PostToolUse", "UserPromptSubmit"])
    def test_context_usage_is_unknown_when_the_bridge_omits_it(self, name: str) -> None:
        hook = _parse("pi", name, PiProtocol)
        assert isinstance(hook, HookInputPostToolUse | HookInputUserPromptSubmit)
        fields = hook.postToolUse if isinstance(hook, HookInputPostToolUse) else hook.userPromptSubmit
        assert fields is not None
        assert fields.frontend_kwargs().items() >= {"context_window": None, "context_tokens": None}.items()

    def test_post_tool_use_carries_the_parent_tool_call_id(self) -> None:
        hook = _parse("pi", "PostToolUse", PiProtocol, overrides={"parent_tool_call_id": "call-1"})
        assert isinstance(hook, HookInputPostToolUse)
        assert hook.postToolUse is not None
        assert hook.postToolUse.frontend_kwargs()["parent_tool_call_id"] == "call-1"

    def test_post_tool_use(self) -> None:
        hook = _parse("pi", "PostToolUse", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "PostToolUse",
            "postToolUse": {
                "toolName": "execute_command",
                "parameters": {"command": "ls -la"},
                "success": True,
                "executionTimeMs": 0,
                "result": "file1\nfile2",
                "changedPaths": [],
            },
        }

    @pytest.mark.parametrize(
        ("reason", "source"),
        [("startup", "startup"), ("new", "new"), ("resume", "resume"), ("reload", "resume"), ("fork", "resume")],
    )
    def test_task_start_maps_session_start_reason(self, reason: str, source: str) -> None:
        hook = _parse("pi", "TaskStart", PiProtocol, overrides={"source": reason})
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "TaskStart",
            "taskStart": {"task": "", "source": source},
        }

    def test_user_prompt_submit(self) -> None:
        hook = _parse("pi", "UserPromptSubmit", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "UserPromptSubmit",
            "userPromptSubmit": {"userMessage": "Add a new test for the parser."},
        }

    def test_pre_compact(self) -> None:
        hook = _parse("pi", "PreCompact", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "PreCompact",
            "preCompact": {"conversationLength": 0, "estimatedTokens": 1000},
        }

    def test_stop(self) -> None:
        hook = _parse("pi", "Stop", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "Stop",
            "stop": {"stopHookActive": False, "lastAssistantMessage": ""},
        }

    def test_subagent_stop(self) -> None:
        hook = _parse("pi", "SubagentStop", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "agentType": "general-purpose",
            "agentId": "fixture-agent-id",
            "hookName": "SubagentStop",
            "subagentStop": {"stopHookActive": False, "lastAssistantMessage": ""},
        }

    @pytest.mark.parametrize("tool_name", ["process", "background_command"])
    def test_background_command_start_is_a_shell_command(self, tool_name: str) -> None:
        hook = _parse(
            "pi",
            "PreToolUse",
            PiProtocol,
            overrides={"tool_name": tool_name, "tool_input": {"action": "start", "command": "just build"}},
        )
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "execute_command"
        assert hook.preToolUse.parameters["command"] == "just build"

    def test_process_list_has_no_shell_command(self) -> None:
        hook = _parse(
            "pi",
            "PreToolUse",
            PiProtocol,
            overrides={"tool_name": "process", "tool_input": {"action": "list"}},
        )
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert not hook.preToolUse.parameters.get("command")

    def test_tools_read_converts_offset_and_limit_to_a_line_range(self) -> None:
        hook = _parse("pi", "tools/Read", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "read_file",
                "parameters": {"path": "/home/user/project/README.md", "start_line": 10, "end_line": 59},
            },
        }

    def test_tools_read_without_a_limit_is_unbounded(self) -> None:
        hook = _parse(
            "pi",
            "tools/Read",
            PiProtocol,
            overrides={"tool_input": {"path": "/home/user/project/README.md"}},
        )
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.parameters == {"path": "/home/user/project/README.md"}

    def test_tools_edit_renders_every_replacement(self) -> None:
        hook = _parse("pi", "tools/Edit", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "replace_in_file",
                "parameters": {
                    "path": "/home/user/project/src/app.py",
                    "diff": (
                        "------- SEARCH\nold one\n=======\nnew one\n+++++++ REPLACE\n"
                        "------- SEARCH\nold two\n=======\nnew two\n+++++++ REPLACE"
                    ),
                },
            },
        }

    def test_tools_write(self) -> None:
        hook = _parse("pi", "tools/Write", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "write_to_file",
                "parameters": {
                    "path": "/home/user/project/src/app.py",
                    "diff": "------- SEARCH\n=======\nnew file\n+++++++ REPLACE",
                },
            },
        }

    def test_tools_delegate_agent_maps_to_spawn_agent(self) -> None:
        hook = _parse("pi", "tools/DelegateAgent", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "spawn_agent",
                "parameters": {
                    "definition": "worker",
                    "task": 'Run exactly: herdr agent prompt w1:p1 "HANDOFF-ACK w1:p1"',
                },
            },
        }

    def test_tools_continue_agent_maps_to_spawn_agent(self) -> None:
        hook = _parse("pi", "tools/DelegateAgent", PiProtocol, overrides={"tool_name": "continue_agent"})
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "spawn_agent"

    @pytest.mark.parametrize("tool_name", ["fork", "fork_resume"])
    def test_tools_fork_maps_to_spawn_agent(self, tool_name: str) -> None:
        hook = _parse("pi", "tools/DelegateAgent", PiProtocol, overrides={"tool_name": tool_name})
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "spawn_agent"

    def test_tools_mcp_splits_adapter_direct_tool_name(self) -> None:
        hook = _parse("pi", "tools/Mcp", PiProtocol)
        assert hook.model_dump() == {
            **_PI_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {
                "toolName": "use_mcp_tool",
                "parameters": {
                    "server_name": "memory",
                    "tool_name": "create_entities",
                    "arguments": json.dumps({"project": "demo", "entities": [{"name": "e1"}]}),
                },
            },
        }

    def test_tools_mcp_splits_core_tool_name(self) -> None:
        hook = _parse("pi", "tools/Mcp", PiProtocol, overrides={"tool_name": "mcp__memory__read_graph"})
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.parameters["server_name"] == "memory"
        assert hook.preToolUse.parameters["tool_name"] == "read_graph"

    def test_agent_tool_maps_to_spawn_agent(self) -> None:
        hook = _parse("pi", "tools/Mcp", PiProtocol, overrides={"tool_name": "Agent", "tool_input": {}})
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "spawn_agent"

    @pytest.mark.parametrize(
        ("tool_name", "canonical"),
        [
            ("steer_agent", "steer_agent"),
            ("interrupt_agent", "interrupt_agent"),
            ("reply_agent", "reply_agent"),
            ("close_agent", "close_agent"),
        ],
    )
    def test_herdsman_tools_map_only_spawning_ones_to_spawn_agent(self, tool_name: str, canonical: str) -> None:
        hook = _parse("pi", "tools/Mcp", PiProtocol, overrides={"tool_name": tool_name, "tool_input": {}})
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == canonical

    def test_plan_mode_complete_maps_to_the_plan_response_tool(self) -> None:
        hook = _parse("pi", "tools/Mcp", PiProtocol, overrides={"tool_name": "plan_mode_complete", "tool_input": {}})
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "plan_mode_respond"


class TestOpencodeNormalisation:
    def test_pre_tool_use(self) -> None:
        hook = _parse("opencode", "PreToolUse", OpencodeProtocol)
        assert hook.model_dump() == {
            **_OPENCODE_ENVELOPE,
            "hookName": "PreToolUse",
            "preToolUse": {"toolName": "execute_command", "parameters": {"command": "ls -la"}},
        }

    def test_post_tool_use(self) -> None:
        hook = _parse("opencode", "PostToolUse", OpencodeProtocol)
        assert isinstance(hook, HookInputPostToolUse)
        assert hook.postToolUse is not None
        assert hook.postToolUse.success is True
        assert hook.postToolUse.result == "file1\nfile2"

    def test_task_start(self) -> None:
        hook = _parse("opencode", "TaskStart", OpencodeProtocol)
        assert hook.model_dump() == {
            **_OPENCODE_ENVELOPE,
            "hookName": "TaskStart",
            "taskStart": {"task": "", "source": "startup"},
        }

    def test_user_prompt_submit(self) -> None:
        hook = _parse("opencode", "UserPromptSubmit", OpencodeProtocol)
        assert isinstance(hook, HookInputUserPromptSubmit)
        assert hook.userPromptSubmit is not None
        assert hook.userPromptSubmit.userMessage == "Add a new test for the parser."

    def test_stop(self) -> None:
        hook = _parse("opencode", "Stop", OpencodeProtocol, overrides={"stop_hook_active": True})
        assert hook.model_dump() == {
            **_OPENCODE_ENVELOPE,
            "hookName": "Stop",
            "stop": {"stopHookActive": True, "lastAssistantMessage": ""},
        }

    def test_child_session_is_a_subagent(self) -> None:
        overrides = {"agent_type": "explore", "agent_id": "ses_child"}
        hook = _parse("opencode", "PreToolUse", OpencodeProtocol, overrides=overrides)
        assert hook.agentType == "explore"
        assert hook.agentId == "ses_child"

    def test_tools_read_converts_offset_and_limit_to_a_line_range(self) -> None:
        hook = _parse("opencode", "tools/Read", OpencodeProtocol)
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "read_file"
        assert hook.preToolUse.parameters == {"path": "src/app.py", "start_line": 10, "end_line": 14}

    def test_tools_edit_renders_the_replacement(self) -> None:
        hook = _parse("opencode", "tools/Edit", OpencodeProtocol)
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "replace_in_file"
        assert hook.preToolUse.parameters == {
            "path": "src/app.py",
            "diff": "------- SEARCH\nold\n=======\nnew\n+++++++ REPLACE",
        }

    def test_tools_patch_reads_the_file_and_change_from_the_patch_text(self) -> None:
        hook = _parse("opencode", "tools/Patch", OpencodeProtocol)
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "replace_in_file"
        assert hook.preToolUse.parameters == {
            "path": "src/app.py",
            "diff": "------- SEARCH\ncontext\nold\n=======\ncontext\nnew\n+++++++ REPLACE",
        }

    def test_tools_shell_runs_in_its_workdir(self) -> None:
        hook = _parse("opencode", "tools/Shell", OpencodeProtocol)
        assert hook.workspaceRoots == ["/home/user/project/sub/repo"]

    def test_tools_subagent_spawns_an_agent_with_its_prompt(self) -> None:
        hook = _parse("opencode", "tools/Subagent", OpencodeProtocol)
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "spawn_agent"
        assert hook.preToolUse.parameters["prompt"] == "Read a.txt"

    def test_tools_write(self) -> None:
        hook = _parse("opencode", "tools/Write", OpencodeProtocol)
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "write_to_file"
        assert hook.preToolUse.parameters == {
            "path": "src/new.py",
            "diff": "------- SEARCH\n=======\nprint('hi')\n+++++++ REPLACE",
        }

    def test_tools_skill_reads_its_id(self) -> None:
        hook = _parse("opencode", "tools/Skill", OpencodeProtocol)
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "use_skill"
        assert hook.preToolUse.parameters == {"skill": "git-usage"}

    def test_tools_mcp_splits_the_bridged_tool_name(self) -> None:
        hook = _parse("opencode", "tools/Mcp", OpencodeProtocol)
        assert isinstance(hook, HookInputPreToolUse)
        assert hook.preToolUse is not None
        assert hook.preToolUse.toolName == "use_mcp_tool"
        assert hook.preToolUse.parameters["server_name"] == "memory"
        assert hook.preToolUse.parameters["tool_name"] == "create_entities"


class TestFrontendAsymmetries:
    def test_kiro_omits_read_path_where_claude_code_always_emits_it(self) -> None:
        kiro_hook = _parse("kiro", "tools/Grep", KiroProtocol)
        assert isinstance(kiro_hook, HookInputPreToolUse)
        assert kiro_hook.preToolUse is not None
        assert kiro_hook.preToolUse.parameters == {}
        assert "path" not in kiro_hook.preToolUse.parameters

        claude_code_hook = _parse(
            "claude-code",
            "tools/Read",
            ClaudeCodeProtocol,
            overrides={"tool_input": {}},
        )
        assert isinstance(claude_code_hook, HookInputPreToolUse)
        assert claude_code_hook.preToolUse is not None
        assert claude_code_hook.preToolUse.parameters == {"path": ""}
        assert "path" in claude_code_hook.preToolUse.parameters

    def test_kiro_shell_parameters_pass_through_where_claude_code_drops_unknown_keys(
        self,
    ) -> None:
        kiro_hook = _parse("kiro", "tools/Shell", KiroProtocol)
        assert isinstance(kiro_hook, HookInputPreToolUse)
        assert kiro_hook.preToolUse is not None
        assert kiro_hook.preToolUse.parameters == {
            "command": "ls -la",
            "summary": "list files",
        }

        claude_code_hook = _parse("claude-code", "PreToolUse", ClaudeCodeProtocol)
        assert isinstance(claude_code_hook, HookInputPreToolUse)
        assert claude_code_hook.preToolUse is not None
        assert claude_code_hook.preToolUse.parameters == {"command": "ls -la"}

    def test_kiro_duration_normalises_to_zero_where_payload_carries_none(
        self,
    ) -> None:
        kiro_hook = _parse("kiro", "PostToolUse", KiroProtocol)
        assert isinstance(kiro_hook, HookInputPostToolUse)
        assert kiro_hook.postToolUse is not None
        assert kiro_hook.postToolUse.executionTimeMs == 0

    def test_kiro_and_claude_code_tool_responses_normalise_to_the_output_text(
        self,
    ) -> None:
        kiro_hook = _parse("kiro", "PostToolUse", KiroProtocol)
        assert isinstance(kiro_hook, HookInputPostToolUse)
        assert kiro_hook.postToolUse is not None
        assert kiro_hook.postToolUse.result == "file1\nfile2"

        claude_code_hook = _parse("claude-code", "PostToolUse", ClaudeCodeProtocol)
        assert isinstance(claude_code_hook, HookInputPostToolUse)
        assert claude_code_hook.postToolUse is not None
        assert claude_code_hook.postToolUse.result == "file1\nfile2"

    def test_claude_code_agent_withheld_report_sets_the_agent_id(self) -> None:
        hook = _parse(
            "claude-code",
            "PostToolUse",
            ClaudeCodeProtocol,
            overrides={"tool_name": "Agent", "tool_response": _agent_response(_WITHHELD_REPORT_TEXT)},
        )
        assert isinstance(hook, HookInputPostToolUse)
        assert hook.postToolUse is not None
        assert hook.postToolUse.frontend_kwargs()["withheld_report_agent_id"] == "agent-abc"

    def test_claude_code_agent_delivered_report_leaves_the_agent_id_empty(self) -> None:
        hook = _parse(
            "claude-code",
            "PostToolUse",
            ClaudeCodeProtocol,
            overrides={"tool_name": "Agent", "tool_response": _agent_response("All done.")},
        )
        assert isinstance(hook, HookInputPostToolUse)
        assert hook.postToolUse is not None
        assert hook.postToolUse.frontend_kwargs()["withheld_report_agent_id"] == ""

    def test_claude_code_withheld_text_without_agent_id_leaves_the_agent_id_empty(self) -> None:
        response = {"content": [{"type": "text", "text": _WITHHELD_REPORT_TEXT}]}
        hook = _parse(
            "claude-code",
            "PostToolUse",
            ClaudeCodeProtocol,
            overrides={"tool_name": "Workflow", "tool_response": response},
        )
        assert isinstance(hook, HookInputPostToolUse)
        assert hook.postToolUse is not None
        assert hook.postToolUse.frontend_kwargs()["withheld_report_agent_id"] == ""

    def test_non_claude_code_frontend_adds_no_frontend_kwargs(self) -> None:
        hook = _parse("kiro", "PostToolUse", KiroProtocol)
        assert isinstance(hook, HookInputPostToolUse)
        assert hook.postToolUse is not None
        assert hook.postToolUse.frontend_kwargs() == {}

    def test_antigravity_derives_success_from_an_error_string(self) -> None:
        antigravity_hook = _parse(
            "antigravity",
            "PostToolUse",
            AntigravityProtocol,
            overrides={"error": "exit status 1"},
        )
        assert isinstance(antigravity_hook, HookInputPostToolUse)
        assert antigravity_hook.postToolUse is not None
        assert antigravity_hook.postToolUse.success is False
        assert antigravity_hook.postToolUse.result == "exit status 1"

        kiro_hook = _parse("kiro", "PostToolUse", KiroProtocol)
        assert isinstance(kiro_hook, HookInputPostToolUse)
        assert kiro_hook.postToolUse is not None
        assert kiro_hook.postToolUse.success is True
